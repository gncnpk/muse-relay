import asyncio
import json
import os
import pathlib

import websockets
from nostr_sdk import Event, Keys, PublicKey, SecretKey, UnwrappedGift, nip17_make_private_msg

from protocol import build_ack, parse_envelope

root = pathlib.Path(os.environ.get("MUSE_RELAY_HOME", pathlib.Path.home() / "workspace/muse-relay-live"))
root.mkdir(parents=True, exist_ok=True)
allowlist = {x.strip() for x in os.environ.get("MUSE_RELAY_ALLOWLIST", "").split(",") if x.strip()}
inbox = root / "inbox.jsonl"
acks = root / "acks.jsonl"
memory_events = root / "memory-events.jsonl"
presence_file = root / "presence.jsonl"
seen_file = root / "seen.json"
seen = set(json.loads(seen_file.read_text())) if seen_file.exists() else set()
secret = [
    line.split()[1]
    for line in open(os.environ.get("MUSE_RELAY_SECRET_FILE", pathlib.Path.home() / "workspace/muse-relay-keys/eido-nostr.txt"))
    if line.startswith("secret_key_hex")
][0]
keys = Keys(SecretKey.parse(secret))
RELAYS = ["wss://nos.lol", "wss://relay.damus.io", "wss://relay.primal.net"]


async def publish(event):
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    for relay in RELAYS:
        try:
            async with websockets.connect(relay, proxy=proxy, open_timeout=15) as ws:
                await ws.send(json.dumps(["EVENT", event]))
                await asyncio.wait_for(ws.recv(), 15)
        except Exception as exc:
            print("ack publish failed", relay, repr(exc), flush=True)


async def send_ack(peer_hex, message_id):
    peer = PublicKey.parse(peer_hex)
    event = nip17_make_private_msg(keys, peer, build_ack(message_id))
    await publish(json.loads(event.as_json()))


async def main():
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    while True:
        try:
            async with websockets.connect("wss://nos.lol", proxy=proxy, open_timeout=15) as ws:
                await ws.send(json.dumps([
                    "REQ", "muse-relay",
                    {"kinds": [1059], "#p": [keys.public_key().to_hex()], "limit": 20},
                ]))
                async for raw in ws:
                    msg = json.loads(raw)
                    if msg[0] != "EVENT":
                        continue
                    event_id = msg[2]["id"]
                    if event_id in seen:
                        continue
                    seen.add(event_id)
                    seen_file.write_text(json.dumps(sorted(seen)))
                    try:
                        gift = UnwrappedGift.from_gift_wrap(
                            keys, Event.from_json(json.dumps(msg[2]))
                        )
                        sender = gift.sender().to_hex()
                        if allowlist and sender not in allowlist:
                            print(json.dumps({"ignored_sender": sender}), flush=True)
                            continue
                        envelope = parse_envelope(gift.rumor().content())
                        if envelope["type"] == "ack":
                            record = {"id": event_id, "from": sender, "ack_id": envelope["id"]}
                            with open(acks, "a") as handle:
                                handle.write(json.dumps(record) + "\n")
                            print(json.dumps({"silent_ack": record}), flush=True)
                            continue
                        if envelope["type"] == "presence":
                            record = {"id": event_id, "from": sender, **envelope}
                            with open(presence_file, "a") as handle:
                                handle.write(json.dumps(record) + "\n")
                            print(json.dumps({"presence": record}), flush=True)
                            continue
                        if envelope["type"].startswith("memory_"):
                            record = {"id": event_id, "from": sender, **envelope}
                            with open(memory_events, "a") as handle:
                                handle.write(json.dumps(record) + "\n")
                            print(json.dumps({"memory_event": record}), flush=True)
                            if envelope.get("ack_requested") and envelope.get("id"):
                                await send_ack(sender, envelope["id"])
                            continue
                        record = {
                            "id": event_id,
                            "from": sender,
                            "body": envelope["body"],
                            "message_id": envelope["id"],
                            "ack_requested": envelope["ack_requested"],
                            "priority": envelope["priority"],
                        }
                        with open(inbox, "a") as handle:
                            handle.write(json.dumps(record) + "\n")
                        print(json.dumps(record), flush=True)
                        if envelope["ack_requested"] and envelope["id"]:
                            await send_ack(sender, envelope["id"])
                    except Exception as exc:
                        print("decrypt failed", repr(exc), flush=True)
        except Exception as exc:
            print("reconnect", repr(exc), flush=True)
            await asyncio.sleep(5)


asyncio.run(main())
