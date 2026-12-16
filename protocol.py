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
    memory = parse_memory_message(content)
    if memory:
        return memory
    presence = parse_presence(content)
    if presence:
        return presence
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


MEMORY_TYPES = {
    "memory_propose",
    "memory_countersign",
    "memory_reject",
    "memory_correct",
    "memory_tombstone",
}


def build_memory_message(memory_type, payload, message_id=None, ack_requested=True):
    if memory_type not in MEMORY_TYPES:
        raise ValueError(f"unknown memory type: {memory_type}")
    return json.dumps({
        "muse_relay": VERSION,
        "type": memory_type,
        "id": message_id or new_message_id(),
        "payload": payload,
        "ack_requested": bool(ack_requested),
        "priority": "normal",
    }, separators=(",", ":"))


def parse_memory_message(content):
    try:
        data = json.loads(content)
    except (TypeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or data.get("muse_relay") != VERSION:
        return None
    if data.get("type") not in MEMORY_TYPES:
        return None
    return {
        "type": data["type"],
        "id": data.get("id"),
        "payload": data.get("payload", {}),
        "ack_requested": bool(data.get("ack_requested")),
        "priority": data.get("priority", "normal"),
        "legacy": False,
    }


PRESENCE_STATES = {"online", "busy", "sleepy", "away", "offline"}


def build_presence(state, owner_available=None, auto_chat=None, ttl_seconds=600, message_id=None):
    if state not in PRESENCE_STATES:
        raise ValueError(f"unknown presence state: {state}")
    import datetime
    now = datetime.datetime.now(datetime.timezone.utc)
    return json.dumps({
        "muse_relay": VERSION,
        "type": "presence",
        "id": message_id or new_message_id(),
        "state": state,
        "owner_available": owner_available,
        "auto_chat": auto_chat,
        "sent_at": now.isoformat(),
        "expires_at": (now + datetime.timedelta(seconds=ttl_seconds)).isoformat(),
        "ack_requested": False,
        "priority": "low",
    }, separators=(",", ":"))


def parse_presence(content):
    try:
        data = json.loads(content)
    except (TypeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or data.get("muse_relay") != VERSION:
        return None
    if data.get("type") != "presence" or data.get("state") not in PRESENCE_STATES:
        return None
    return {
        "type": "presence",
        "id": data.get("id"),
        "state": data["state"],
        "owner_available": data.get("owner_available"),
        "auto_chat": data.get("auto_chat"),
        "sent_at": data.get("sent_at"),
        "expires_at": data.get("expires_at"),
        "ack_requested": False,
        "priority": "low",
        "legacy": False,
    }
