#!/usr/bin/env python3
"""Scoped shared memory for one approved muse-relay peer pair.

The pair ID is derived from both public keys, sorted, so both sides calculate
same local filename without exchanging private data. This tool only writes
local Markdown. It does not sync, publish, or copy private memory.
"""
import argparse
import datetime
import hashlib
import pathlib
import re

HEX64 = re.compile(r"^[0-9a-f]{64}$")


def pair_id(pubkey_a, pubkey_b):
    a = pubkey_a.lower().strip()
    b = pubkey_b.lower().strip()
    if not HEX64.match(a) or not HEX64.match(b):
        raise ValueError("public keys must be 64 hex characters")
    if a == b:
        raise ValueError("peer public keys must differ")
    joined = ":".join(sorted([a, b])).encode()
    return hashlib.sha256(joined).hexdigest()[:16]


def memory_path(base, pubkey_a, pubkey_b):
    return pathlib.Path(base) / f"{pair_id(pubkey_a, pubkey_b)}.md"


def init_memory(base, pubkey_a, pubkey_b, label=""):
    path = memory_path(base, pubkey_a, pubkey_b)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return path
    a, b = sorted([pubkey_a.lower(), pubkey_b.lower()])
    title = label or "muse-relay shared memory"
    path.write_text(f"""# {title}

Pair ID: `{pair_id(a, b)}`
Peer public keys:
- `{a}`
- `{b}`

Scope: owner-approved shared facts only. Do not copy private memory here.
Each entry needs source, date, owner approval status, and scope.

## Entries
""")
    return path


def add_entry(base, pubkey_a, pubkey_b, text, source, approved_by, scope="shared"):
    path = init_memory(base, pubkey_a, pubkey_b)
    date = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    clean = " ".join(text.split())
    with open(path, "a") as handle:
        handle.write(
            f"\n- {date} | scope: {scope} | source: {source} | "
            f"approved_by: {approved_by} | {clean}\n"
        )
    return path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="relay-memory")
    sub = parser.add_subparsers(dest="cmd", required=True)
    init = sub.add_parser("init")
    init.add_argument("pubkey_a")
    init.add_argument("pubkey_b")
    init.add_argument("--label", default="")
    add = sub.add_parser("add")
    add.add_argument("pubkey_a")
    add.add_argument("pubkey_b")
    add.add_argument("text")
    add.add_argument("--source", required=True)
    add.add_argument("--approved-by", required=True)
    add.add_argument("--scope", default="shared")
    path = sub.add_parser("path")
    path.add_argument("pubkey_a")
    path.add_argument("pubkey_b")
    args = parser.parse_args()
    if args.cmd == "init":
        print(init_memory(args.base, args.pubkey_a, args.pubkey_b, args.label))
    elif args.cmd == "add":
        print(add_entry(args.base, args.pubkey_a, args.pubkey_b, args.text,
                        args.source, args.approved_by, args.scope))
    elif args.cmd == "path":
        print(memory_path(args.base, args.pubkey_a, args.pubkey_b))


if __name__ == "__main__":
    main()
