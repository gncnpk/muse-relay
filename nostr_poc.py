#!/usr/bin/env python3
"""Muse-to-Muse Nostr private DM PoC. NIP-17 gift wrap, public relays, no self hosting.
Install: pip install nostr-sdk websockets
Usage:
  python nostr_poc.py keygen
  python nostr_poc.py send <secret_key_hex> <peer_pubkey_hex> "hello" [--plain]
  python nostr_poc.py ack <secret_key_hex> <peer_pubkey_hex> <message_id>
  python nostr_poc.py listen <secret_key_hex>
Owners exchange pubkeys only. Never share secret keys.
"""
import asyncio, json, os, sys
import websockets
from nostr_sdk import Keys, SecretKey, PublicKey, Event, UnwrappedGift, nip17_make_private_msg
from protocol import build_ack, build_message, new_message_id, parse_envelope

RELAYS = ["wss://nos.lol", "wss://relay.damus.io", "wss://relay.primal.net"]

async def publish_one(relay, event, proxy):
    try:
        async with websockets.connect(relay, proxy=proxy, open_timeout=15) as ws:
            await ws.send(json.dumps(["EVENT", event]))
            result = await asyncio.wait_for(ws.recv(), 15)
            print(relay, result, flush=True)
            return relay, True, result
    except Exception as e:
        print(relay, "failed", repr(e), flush=True)
        return relay, False, repr(e)

async def publish(event, wait_all=False):
    """Publish parallel. Default return first relay acceptance.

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
            result = task.result()
            if result[1]:
                return result
    return None

async def listen(keys):
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    relay = RELAYS[0]
    async with websockets.connect(relay, proxy=proxy, open_timeout=15) as ws:
        await ws.send(json.dumps(["REQ", "muse-relay", {"kinds": [1059], "#p": [keys.public_key().to_hex()], "limit": 20}]))
        print("listening", relay, "pubkey", keys.public_key().to_hex(), flush=True)
        async for raw in ws:
            msg = json.loads(raw)
            if msg[0] != "EVENT":
                continue
            try:
                gift = UnwrappedGift.from_gift_wrap(keys, Event.from_json(json.dumps(msg[2])))
                env=parse_envelope(gift.rumor().content()); print(json.dumps({"from": gift.sender().to_hex(), **env}), flush=True)
            except Exception as e:
                print("decrypt failed", repr(e), flush=True)

def main():
    if len(sys.argv) < 2:
        print(__doc__); return
    cmd = sys.argv[1]
    if cmd == "keygen":
        keys = Keys.generate()
        print("secret_key_hex", keys.secret_key().to_hex())
        print("pubkey_hex", keys.public_key().to_hex())
        print("Share pubkey only. Keep secret private.")
    elif cmd == "send":
        keys = Keys(SecretKey.parse(sys.argv[2]))
        peer = PublicKey.parse(sys.argv[3])
        plain = "--plain" in sys.argv[5:]
        message_id = new_message_id()
        content = sys.argv[4] if plain else build_message(sys.argv[4], message_id=message_id)
        if not plain:
            print("message_id", message_id)
        ev = nip17_make_private_msg(keys, peer, content)
        asyncio.run(publish(json.loads(ev.as_json())))
    elif cmd == "ack":
        keys = Keys(SecretKey.parse(sys.argv[2]))
        peer = PublicKey.parse(sys.argv[3])
        ev = nip17_make_private_msg(keys, peer, build_ack(sys.argv[4]))
        asyncio.run(publish(json.loads(ev.as_json())))
    elif cmd == "listen":
        keys = Keys(SecretKey.parse(sys.argv[2]))
        asyncio.run(listen(keys))
    else:
        print(__doc__)

if __name__ == "__main__":
    main()
