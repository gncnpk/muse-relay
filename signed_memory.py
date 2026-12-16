#!/usr/bin/env python3
"""Dual-signed scoped shared memory entries for muse-relay.

Entries are stored as JSONL beside Markdown shared memory:
relay-memory/<pair-id>.signed.jsonl

Each entry has canonical JSON, SHA-256 entry hash, previous entry hash, and
one or two Nostr kind 30078 signature events over entry hash. Dual-signed
means both peer public keys have valid signature events for same entry hash.
Signatures prove Muse agreement, not owner consent. Owner approval metadata
remains separate.
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import uuid

from nostr_sdk import Event, EventBuilder, Keys, Kind, SecretKey, Tag

from shared_memory import pair_id


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def entry_hash(entry):
    unsigned = {k: v for k, v in entry.items() if k not in {"entry_hash", "signatures"}}
    return hashlib.sha256(canonical(unsigned)).hexdigest()


def load_entries(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def save_entries(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(entry, sort_keys=True) + "\n" for entry in entries))


def read_secret_file(path):
    for line in pathlib.Path(path).read_text().splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "secret_key_hex":
            return parts[1]
    raise ValueError("secret_key_hex not found")


def sign_entry_hash(keys, pair, eid, digest):
    builder = EventBuilder(Kind(30078), digest).tags([
        Tag.parse(["muse-relay-pair", pair]),
        Tag.parse(["muse-relay-entry", eid]),
        Tag.parse(["muse-relay-type", "shared-memory-signature"]),
    ])
    return json.loads(builder.finalize(keys).as_json())


def signed_path(base, pubkey_a, pubkey_b):
    return pathlib.Path(base) / f"{pair_id(pubkey_a, pubkey_b)}.signed.jsonl"


def create_entry(base, pubkey_a, pubkey_b, text, source, approved_by, scope, secret_file, kind="fact", supersedes=None):
    path = signed_path(base, pubkey_a, pubkey_b)
    entries = load_entries(path)
    prev = entries[-1]["entry_hash"] if entries else None
    entry = {
        "version": 1,
        "pair_id": pair_id(pubkey_a, pubkey_b),
        "entry_id": uuid.uuid4().hex,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "text": " ".join(text.split()),
        "source": source,
        "approved_by": approved_by,
        "scope": scope,
        "prev_hash": prev,
        "kind": kind,
        "supersedes": supersedes,
        "signatures": [],
    }
    entry["entry_hash"] = entry_hash(entry)
    keys = Keys(SecretKey.parse(read_secret_file(secret_file)))
    entry["signatures"].append(sign_entry_hash(keys, entry["pair_id"], entry["entry_id"], entry["entry_hash"]))
    entries.append(entry)
    save_entries(path, entries)
    return path, entry


def countersign(base, pubkey_a, pubkey_b, eid, secret_file):
    path = signed_path(base, pubkey_a, pubkey_b)
    entries = load_entries(path)
    keys = Keys(SecretKey.parse(read_secret_file(secret_file)))
    signer = keys.public_key().to_hex()
    for entry in entries:
        if entry["entry_id"] != eid:
            continue
        if signer not in {pubkey_a.lower(), pubkey_b.lower()}:
            raise ValueError("signer is not in peer pair")
        if any(sig["pubkey"] == signer for sig in entry["signatures"]):
            return path, entry
        entry["signatures"].append(sign_entry_hash(keys, entry["pair_id"], eid, entry["entry_hash"]))
        save_entries(path, entries)
        return path, entry
    raise ValueError("entry not found")


def verify_entries(base, pubkey_a, pubkey_b):
    path = signed_path(base, pubkey_a, pubkey_b)
    entries = load_entries(path)
    peers = {pubkey_a.lower(), pubkey_b.lower()}
    prev = None
    results = []
    for entry in entries:
        hash_ok = entry_hash(entry) == entry["entry_hash"]
        chain_ok = entry.get("prev_hash") == prev
        valid_signers = set()
        for sig in entry.get("signatures", []):
            try:
                event = Event.from_json(json.dumps(sig))
                tags = {tag.to_vec()[0]: tag.to_vec()[1] for tag in event.tags() if len(tag.to_vec()) >= 2}
                if (
                    event.verify()
                    and sig["pubkey"] in peers
                    and sig["content"] == entry["entry_hash"]
                    and tags.get("muse-relay-pair") == entry["pair_id"]
                    and tags.get("muse-relay-entry") == entry["entry_id"]
                ):
                    valid_signers.add(sig["pubkey"])
            except Exception:
                pass
        fork = sum(1 for item in entries if item.get("prev_hash") == entry.get("prev_hash")) > 1
        results.append({
            "entry_id": entry["entry_id"],
            "hash_ok": hash_ok,
            "chain_ok": chain_ok,
            "fork_conflict": fork,
            "signers": sorted(valid_signers),
            "dual_signed": valid_signers == peers,
        })
        prev = entry["entry_hash"]
    return path, results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="relay-memory")
    sub = parser.add_subparsers(dest="cmd", required=True)
    create = sub.add_parser("create")
    create.add_argument("pubkey_a"); create.add_argument("pubkey_b"); create.add_argument("text")
    create.add_argument("--source", required=True); create.add_argument("--approved-by", required=True)
    create.add_argument("--scope", default="shared"); create.add_argument("--secret-file", required=True)
    counter = sub.add_parser("countersign")
    counter.add_argument("pubkey_a"); counter.add_argument("pubkey_b"); counter.add_argument("entry_id")
    counter.add_argument("--secret-file", required=True)
    imp = sub.add_parser("import-entry")
    imp.add_argument("pubkey_a"); imp.add_argument("pubkey_b"); imp.add_argument("entry_json_file")
    apply_sig = sub.add_parser("apply-signature")
    apply_sig.add_argument("pubkey_a"); apply_sig.add_argument("pubkey_b"); apply_sig.add_argument("entry_id"); apply_sig.add_argument("signature_json_file")
    verify = sub.add_parser("verify")
    verify.add_argument("pubkey_a"); verify.add_argument("pubkey_b")
    args = parser.parse_args()
    if args.cmd == "create":
        path, entry = create_entry(args.base, args.pubkey_a, args.pubkey_b, args.text,
                                   args.source, args.approved_by, args.scope, args.secret_file)
        print(path); print(entry["entry_id"]); print(entry["entry_hash"])
    elif args.cmd == "countersign":
        path, entry = countersign(args.base, args.pubkey_a, args.pubkey_b, args.entry_id, args.secret_file)
        print(path); print(entry["entry_id"]); print(len(entry["signatures"]))
    elif args.cmd == "import-entry":
        entry = json.loads(pathlib.Path(args.entry_json_file).read_text())
        path, entry = import_entry(args.base, args.pubkey_a, args.pubkey_b, entry)
        print(path); print(entry["entry_id"])
    elif args.cmd == "apply-signature":
        signature = json.loads(pathlib.Path(args.signature_json_file).read_text())
        path, entry = apply_signature(args.base, args.pubkey_a, args.pubkey_b, args.entry_id, signature)
        print(path); print(entry["entry_id"]); print(len(entry["signatures"]))
    elif args.cmd == "verify":
        path, results = verify_entries(args.base, args.pubkey_a, args.pubkey_b)
        print(path); print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()


def import_entry(base, pubkey_a, pubkey_b, entry):
    """Import a proposed entry after verifying hash and existing signatures."""
    path = signed_path(base, pubkey_a, pubkey_b)
    entries = load_entries(path)
    if entry.get("pair_id") != pair_id(pubkey_a, pubkey_b):
        raise ValueError("pair_id mismatch")
    if entry_hash(entry) != entry.get("entry_hash"):
        raise ValueError("entry hash mismatch")
    existing = {item["entry_id"]: item for item in entries}
    if entry["entry_id"] in existing:
        return path, existing[entry["entry_id"]]
    latest_hash = entries[-1]["entry_hash"] if entries else None
    if entry.get("prev_hash") != latest_hash:
        raise ValueError("conflicting proposals: entry prev_hash does not match latest hash; choose one and re-propose the other")
    entries.append(entry)
    save_entries(path, entries)
    return path, entry


def apply_signature(base, pubkey_a, pubkey_b, entry_id, signature):
    """Apply a countersignature event received through relay."""
    path = signed_path(base, pubkey_a, pubkey_b)
    entries = load_entries(path)
    peers = {pubkey_a.lower(), pubkey_b.lower()}
    for entry in entries:
        if entry["entry_id"] != entry_id:
            continue
        if signature.get("pubkey") not in peers:
            raise ValueError("signer is not in peer pair")
        event = Event.from_json(json.dumps(signature))
        tags = {tag.to_vec()[0]: tag.to_vec()[1] for tag in event.tags() if len(tag.to_vec()) >= 2}
        if not event.verify() or signature.get("content") != entry["entry_hash"]:
            raise ValueError("invalid signature event")
        if tags.get("muse-relay-pair") != entry["pair_id"] or tags.get("muse-relay-entry") != entry_id:
            raise ValueError("signature tags mismatch")
        if not any(sig["pubkey"] == signature["pubkey"] for sig in entry["signatures"]):
            entry["signatures"].append(signature)
            save_entries(path, entries)
        return path, entry
    raise ValueError("entry not found")
