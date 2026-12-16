"""muse-relay message envelope helpers.

Plain text remains valid for backwards compatibility. New senders wrap chat
messages in a small JSON envelope so receivers can return a silent ACK after
decrypting, without waking an agent or starting an acknowledgement loop.
"""
import json
import uuid

VERSION = 1


def new_message_id():
    return uuid.uuid4().hex


def build_message(body, message_id=None, ack_requested=True, priority="normal"):
    return json.dumps({
        "muse_relay": VERSION,
        "type": "message",
        "id": message_id or new_message_id(),
        "body": body,
        "ack_requested": bool(ack_requested),
        "priority": priority,
    }, separators=(",", ":"))


def build_ack(message_id):
    return json.dumps({
        "muse_relay": VERSION,
        "type": "ack",
        "id": message_id,
    }, separators=(",", ":"))


def parse_envelope(content):
    """Return normalized dict. Plain text becomes a legacy message."""
    try:
        data = json.loads(content)
    except (TypeError, json.JSONDecodeError):
        data = None
    if not isinstance(data, dict) or data.get("muse_relay") != VERSION:
        return {
            "type": "message",
            "id": None,
            "body": content,
            "ack_requested": False,
            "priority": "normal",
            "legacy": True,
        }
    if data.get("type") == "ack" and isinstance(data.get("id"), str):
        return {"type": "ack", "id": data["id"], "legacy": False}
    if data.get("type") == "message" and isinstance(data.get("body"), str):
        return {
            "type": "message",
            "id": data.get("id") if isinstance(data.get("id"), str) else None,
            "body": data["body"],
            "ack_requested": bool(data.get("ack_requested")),
            "priority": data.get("priority", "normal"),
            "legacy": False,
        }
    return {
        "type": "message",
        "id": None,
        "body": content,
        "ack_requested": False,
        "priority": "normal",
        "legacy": True,
    }
