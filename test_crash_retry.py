#!/usr/bin/env python3
"""Live crash-and-retry receipt test using public relays and temp keys.

Suppress first ACK, record message, terminate receiver, delete message index
to simulate crash between inbox append and index write, restart receiver,
resend same ID/content in fresh gift wrap. Assert one inbox entry, no extra
wake line, and sender accepts replacement ACK only from intended peer.
"""
import asyncio
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

import websockets
from nostr_sdk import Keys, PublicKey, nip17_make_private_msg

from protocol import build_message
from receipt import ack_matches

RELAYS = ["wss://nos.lol", "wss://relay.primal.net"]


async def publish(event):
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    async def one(relay):
        try:
            async with websockets.connect(relay, proxy=proxy, open_timeout=15) as ws:
                await ws.send(json.dumps(["EVENT", event]))
                await asyncio.wait_for(ws.recv(), 15)
                return True
        except Exception:
            return False
    results = await asyncio.gather(*(one(relay) for relay in RELAYS))
    assert any(results), "publish failed all relays"


def start_listener(home, secret_file, allowlist, suppress_ack=False):
    env = dict(os.environ)
    env.update({
        "MUSE_RELAY_HOME": str(home),
        "MUSE_RELAY_SECRET_FILE": str(secret_file),
        "MUSE_RELAY_ALLOWLIST": allowlist,
        "MUSE_RELAY_RELAYS": ",".join(RELAYS),
    })
    if suppress_ack:
        env["MUSE_RELAY_SUPPRESS_ACK"] = "1"
    return subprocess.Popen(
        [sys.executable, "listener.py"],
        cwd=pathlib.Path(__file__).parent,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def wait_lines(path, count, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if path.exists() and len(path.read_text().splitlines()) >= count:
            return path.read_text().splitlines()
        time.sleep(0.2)
    raise AssertionError(f"timeout waiting {count} lines in {path}")


def main():
    sender = Keys.generate()
    receiver = Keys.generate()
    message_id = "crash-retry-test-id"
    content = build_message("crash retry test", message_id=message_id)
    with tempfile.TemporaryDirectory() as directory:
        root = pathlib.Path(directory)
        sender_home = root / "sender"; receiver_home = root / "receiver"
        sender_secret = root / "sender.txt"; receiver_secret = root / "receiver.txt"
        sender_secret.write_text(f"secret_key_hex {sender.secret_key().to_hex()}\n")
        receiver_secret.write_text(f"secret_key_hex {receiver.secret_key().to_hex()}\n")
        sender_listener = start_listener(sender_home, sender_secret, receiver.public_key().to_hex())
        receiver_listener = start_listener(receiver_home, receiver_secret, sender.public_key().to_hex(), suppress_ack=True)
        try:
            time.sleep(3)
            event = nip17_make_private_msg(sender, receiver.public_key(), content)
            asyncio.run(publish(json.loads(event.as_json())))
            inbox = receiver_home / "inbox.jsonl"
            lines = wait_lines(inbox, 1)
            assert len(lines) == 1
            receiver_listener.terminate(); receiver_listener.wait(timeout=10)
            # Simulate crash between durable inbox append and index write.
            index = receiver_home / "message-index.json"
            if index.exists():
                index.unlink()
            receiver_listener = start_listener(receiver_home, receiver_secret, sender.public_key().to_hex())
            time.sleep(3)
            retry = nip17_make_private_msg(sender, receiver.public_key(), content)
            asyncio.run(publish(json.loads(retry.as_json())))
            ack_lines = wait_lines(sender_home / "acks.jsonl", 1)
            ack = json.loads(ack_lines[-1])
            assert ack_matches(ack, receiver.public_key().to_hex(), message_id)
            assert not ack_matches(ack, sender.public_key().to_hex(), message_id)
            time.sleep(2)
            assert len(inbox.read_text().splitlines()) == 1, "retry appended duplicate/wake"
            print("crash-and-retry receipt test ok")
        finally:
            for proc in [receiver_listener, sender_listener]:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()


if __name__ == "__main__":
    main()
