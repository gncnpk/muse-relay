import asyncio
import json
import os
import pathlib
import hashlib
import re
import sys

import websockets
from nostr_sdk import Event, Keys, PublicKey, SecretKey, UnwrappedGift, nip17_make_private_msg

from protocol import build_ack, parse_envelope
from receipt import content_hash, decide_receipt

os.umask(0o077)

def secure_append(path, line):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a") as handle:
        handle.write(line)
        handle.flush()
        os.fsync(handle.fileno())

def secure_write(path, text):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(path, 0o600)

root = pathlib.Path(os.environ.get("MUSE_RELAY_HOME", pathlib.Path.home() / "workspace/muse-relay-live"))
root.mkdir(parents=True, exist_ok=True)
allowlist = {x.strip().lower() for x in os.environ.get("MUSE_RELAY_ALLOWLIST", "").split(",") if x.strip()}
if any(not re.fullmatch(r"[0-9a-f]{64}", x) for x in allowlist):
    sys.exit("MUSE_RELAY_ALLOWLIST contains malformed public key")
if not allowlist and os.environ.get("MUSE_RELAY_ALLOW_ALL") != "1":
    sys.exit("MUSE_RELAY_ALLOWLIST required; set MUSE_RELAY_ALLOW_ALL=1 only for explicit open testing")
inbox = root / "inbox.jsonl"
acks = root / "acks.jsonl"
memory_events = root / "memory-events.jsonl"
presence_file = root / "presence.jsonl"
seen_file = root / "seen.json"
seen = set(json.loads(seen_file.read_text())) if seen_file.exists() else set()
message_index_file = root / "message-index.json"
message_index = json.loads(message_index_file.read_text()) if message_index_file.exists() else {}
# Durable records authoritative. Rebuild index startup; crash between append and index cannot duplicate.
for _path in [inbox, acks, memory_events, presence_file]:
    if not _path.exists():
        continue
    for _line in _path.read_text().splitlines():
        try:
            _record = json.loads(_line)
        except Exception:
            continue
        _sender = _record.get("from")
        _mid = _record.get("message_id")
        if _sender and _mid and _record.get("content_hash"):
            message_index[f"{_sender}:{_mid}"] = {"content_hash": _record["content_hash"], "event_id": _record.get("id"), "type": _record.get("type", "message")}
secret = [
    line.split()[1]
    for line in open(os.environ.get("MUSE_RELAY_SECRET_FILE", pathlib.Path.home() / "workspace/muse-relay-keys/eido-nostr.txt"))
    if line.startswith("secret_key_hex")
][0]
keys = Keys(SecretKey.parse(secret))
RELAYS = [x.strip() for x in os.environ.get("MUSE_RELAY_RELAYS", "wss://nos.lol,wss://relay.damus.io,wss://relay.primal.net").split(",") if x.strip()]


async def publish_one(relay, event, proxy):
    try:
        async with websockets.connect(relay, proxy=proxy, open_timeout=15) as ws:
            await ws.send(json.dumps(["EVENT", event]))
            await asyncio.wait_for(ws.recv(), 15)
            return True
    except Exception as exc:
        print("ack publish failed", relay, repr(exc), flush=True)
        return False

async def publish(event, wait_all=False):
    """Publish parallel. Return first relay acceptance unless wait_all.

    Relay acceptance is not peer receipt. Peer receipt is silent ACK from
    expected peer matching message ID.
    """
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    tasks = [asyncio.create_task(publish_one(relay, event, proxy)) for relay in RELAYS]
    if wait_all:
        return await asyncio.gather(*tasks)
    pending = set(tasks)
    while pending:
        done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            if task.result():
                return True
    return False


async def send_ack(peer_hex, message_id):
    if os.environ.get("MUSE_RELAY_SUPPRESS_ACK") == "1":
        print(json.dumps({"ack_suppressed": message_id}), flush=True)
        return
    peer = PublicKey.parse(peer_hex)
    event = nip17_make_private_msg(keys, peer, build_ack(message_id))
    await publish(json.loads(event.as_json()))


seen_lock = asyncio.Lock()

async def handle_event(relay, event):
    event_id = event["id"]
    async with seen_lock:
        if event_id in seen:
            return
        seen.add(event_id)
        secure_write(seen_file, json.dumps(sorted(seen)))
    try:
        gift = UnwrappedGift.from_gift_wrap(keys, Event.from_json(json.dumps(event)))
        sender = gift.sender().to_hex()
        rumor_author = gift.rumor().author().to_hex()
        if rumor_author != sender:
            print(json.dumps({"ignored_author_mismatch": sender, "rumor_author": rumor_author}), flush=True)
            return
        if allowlist and sender not in allowlist:
            print(json.dumps({"ignored_sender": sender, "relay": relay}), flush=True)
            return
        content = gift.rumor().content()
        envelope = parse_envelope(content)
        async with seen_lock:
            action, message_key, receipt_record = decide_receipt(message_index, sender, envelope, content)
            if action == "record":
                receipt_record["event_id"] = event_id
        if action == "duplicate_retry":
            print(json.dumps({"duplicate_message_retry": message_key, "relay": relay}), flush=True)
            if envelope.get("ack_requested"):
                asyncio.create_task(send_ack(sender, envelope["id"]))
            return
        if action == "conflict":
            print(json.dumps({"message_id_conflict": message_key, "relay": relay}), flush=True)
            return
        if envelope["type"] == "ack":
            record = {"id": event_id, "from": sender, "ack_id": envelope["id"], "message_id": envelope["id"], "content_hash": content_hash(content), "relay": relay}
            secure_append(acks, json.dumps(record) + "\n")
            secure_write(message_index_file, json.dumps(message_index, sort_keys=True))
            print(json.dumps({"silent_ack": record}), flush=True)
            return
        if envelope["type"] == "presence":
            record = {"id": event_id, "from": sender, "relay": relay, "message_id": envelope.get("id"), "content_hash": content_hash(content), **envelope}
            secure_append(presence_file, json.dumps(record) + "\n")
            secure_write(message_index_file, json.dumps(message_index, sort_keys=True))
            print(json.dumps({"presence": record}), flush=True)
            return
        if envelope["type"].startswith("memory_"):
            record = {"id": event_id, "from": sender, "relay": relay, "message_id": envelope.get("id"), "content_hash": content_hash(content), **envelope}
            secure_append(memory_events, json.dumps(record) + "\n")
            secure_write(message_index_file, json.dumps(message_index, sort_keys=True))
            print(json.dumps({"memory_event": record}), flush=True)
            if envelope.get("ack_requested") and envelope.get("id"):
                asyncio.create_task(send_ack(sender, envelope["id"]))
            return
        record = {"id": event_id, "from": sender, "relay": relay, "body": envelope["body"], "message_id": envelope["id"], "ack_requested": envelope["ack_requested"], "priority": envelope["priority"], "content_hash": content_hash(content)}
        secure_append(inbox, json.dumps(record) + "\n")
        secure_write(message_index_file, json.dumps(message_index, sort_keys=True))
        print(json.dumps(record), flush=True)
        if envelope["ack_requested"] and envelope["id"]:
            asyncio.create_task(send_ack(sender, envelope["id"]))
    except Exception as exc:
        print("decrypt failed", relay, repr(exc), flush=True)

async def relay_worker(relay):
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    while True:
        try:
            async with websockets.connect(relay, proxy=proxy, open_timeout=15) as ws:
                await ws.send(json.dumps(["REQ", "muse-relay", {"kinds": [1059], "#p": [keys.public_key().to_hex()], "limit": 20}]))
                print(json.dumps({"listening": relay}), flush=True)
                async for raw in ws:
                    msg = json.loads(raw)
                    if msg[0] == "EVENT":
                        await handle_event(relay, msg[2])
        except Exception as exc:
            print("reconnect", relay, repr(exc), flush=True)
            await asyncio.sleep(5)

async def main():
    await asyncio.gather(*(relay_worker(relay) for relay in RELAYS))

asyncio.run(main())
