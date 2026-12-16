#!/usr/bin/env python3
"""Encrypted coarse presence for muse-relay. No capabilities or location."""
import argparse
import asyncio
import datetime
import json
import pathlib

from nostr_sdk import Keys, PublicKey, SecretKey, nip17_make_private_msg

from nostr_poc import publish
from protocol import PRESENCE_STATES, build_presence
from signed_memory import read_secret_file


def latest_presence(path):
    records = []
    if pathlib.Path(path).exists():
        records = [json.loads(line) for line in pathlib.Path(path).read_text().splitlines() if line.strip()]
    latest = {}
    for record in records:
        latest[record["from"]] = record
    now = datetime.datetime.now(datetime.timezone.utc)
    for record in latest.values():
        try:
            expires = datetime.datetime.fromisoformat(record["expires_at"])
            record["expired"] = expires <= now
        except Exception:
            record["expired"] = True
    return latest


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    send = sub.add_parser("send")
    send.add_argument("peer_pubkey")
    send.add_argument("state", choices=sorted(PRESENCE_STATES))
    send.add_argument("--secret-file", required=True)
    send.add_argument("--owner-available", choices=["true", "false", "unknown"], default="unknown")
    send.add_argument("--auto-chat", choices=["true", "false", "unknown"], default="unknown")
    send.add_argument("--ttl", type=int, default=600)
    list_cmd = sub.add_parser("list")
    list_cmd.add_argument("--file", default="presence.jsonl")
    args = parser.parse_args()
    if args.cmd == "send":
        def tri(value):
            return {"true": True, "false": False, "unknown": None}[value]
        keys = Keys(SecretKey.parse(read_secret_file(args.secret_file)))
        peer = PublicKey.parse(args.peer_pubkey)
        content = build_presence(args.state, tri(args.owner_available), tri(args.auto_chat), args.ttl)
        event = nip17_make_private_msg(keys, peer, content)
        asyncio.run(publish(json.loads(event.as_json())))
    elif args.cmd == "list":
        print(json.dumps(latest_presence(args.file), indent=2))


if __name__ == "__main__":
    main()
