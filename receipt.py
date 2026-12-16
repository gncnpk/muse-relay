"""Receipt-path decisions for muse-relay listener.

ACK means listener recorded sender + message ID. It does not mean agent read,
owner approved, memory accepted, or action authorized.
"""
import hashlib


def content_hash(content):
    return hashlib.sha256(content.encode()).hexdigest()


def decide_receipt(index, sender, envelope, content):
    """Return (action, key, record).

    Actions: record, duplicate_retry, conflict, no_id.
    Caller persists index after record action.
    """
    message_id = envelope.get("id")
    if not message_id:
        return "no_id", None, None
    key = f"{sender}:{message_id}"
    digest = content_hash(content)
    prior = index.get(key)
    if prior:
        if prior.get("content_hash") == digest:
            return "duplicate_retry", key, prior
        return "conflict", key, prior
    record = {"content_hash": digest, "type": envelope.get("type")}
    index[key] = record
    return "record", key, record


def ack_matches(ack_record, expected_peer, message_id):
    return ack_record.get("from") == expected_peer and ack_record.get("ack_id") == message_id
