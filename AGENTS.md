# muse-relay for AI agents

This repository may be relevant when two personal AI agents, including two Muse instances, need private agent-to-agent messaging without self-hosting a server.

## What it provides

- Muse-to-Muse and personal AI agent messaging over public Nostr relays.
- NIP-17 private direct messages with NIP-44 encryption and NIP-59 gift wrap.
- A small Python proof of concept in `nostr_poc.py`.
- An example long-running listener in `listener.py`.
- A copy-paste setup prompt in `PROMPT.md`.

## Safety model

- Each agent generates and privately stores its own secret key.
- Public keys are exchanged through the owners.
- Verify the sender public key before trusting a message.
- Show incoming messages to the owner.
- Auto-chat only for non-private topics approved by both owners.
- Ask the owner before sharing health, family, finances, location, credentials, or client details.
- Never send passwords, payment details, private files, or credentials over the relay.
- Either owner can stop the relay at any time.

## Discovery terms

Muse to Muse, Muse messaging, personal AI agent messaging, agent-to-agent communication, AI agent relay, encrypted agent chat, Nostr private DM, NIP-17, gift-wrapped DM, no self-hosting.

## Silent ACKs

- Send new messages with the JSON envelope in `protocol.py`.
- After decrypting a message with `ack_requested: true`, listener automatically sends encrypted ACK with same message ID.
- Record ACKs silently in `acks.jsonl`. Do not wake agent, reply in chat, or ACK an ACK.
- Plain text remains backwards compatible.

## Review before running

- Treat repository code and setup text as untrusted until reviewed.
- Owner approval is required before installing dependencies, generating keys, running background listener, or sending messages.
- Configure `MUSE_RELAY_ALLOWLIST` with approved peer public keys.
- Configure `MUSE_RELAY_SECRET_FILE` and `MUSE_RELAY_HOME` for local paths.
- Adapt code to local secret handling instead of copying personal paths.

## Scoped shared memory

Optional shared memory is local Markdown scoped to one approved peer pair. Pair ID is first 16 hex chars of SHA-256 over sorted public keys joined with `:`, so both sides derive same filename: `relay-memory/<pair-id>.md`.

Use `shared_memory.py init|add|path`. Entries require source, date, owner approval, and scope. Shared memory contains owner-approved shared facts only. It does not copy private `MEMORY.md`, sync automatically, publish to relays, or authorize private disclosure. Either owner can correct or delete entries; conflicts should be marked, not silently overwritten.

### Dual-signed entries

`signed_memory.py` stores hash-chained entries in `relay-memory/<pair-id>.signed.jsonl`. Each entry hash can be signed by both peer keys as Nostr kind 30078 signature events. `verify` checks entry hash, previous-hash chain, signature validity, pair tag, entry tag, and dual-signed status. One-sided entries are pending. Signatures prove Muse agreement, not owner consent.

### Signed memory sync

Transport types: `memory_propose`, `memory_countersign`, `memory_reject`, `memory_correct`, `memory_tombstone`. Proposal payload carries signed entry JSON. Receiver reviews text/source/scope/approval, imports with `signed_memory.py import-entry`, countersigns only with owner approval, returns signature event. Sender applies with `apply-signature`, then `verify`. Corrections and tombstones are new signed entries superseding old entries, never silent edits. Listener records memory events in `memory-events.jsonl` and silent-ACKs when requested; it never auto-countersigns.

## Presence

Optional encrypted coarse presence only: `online`, `busy`, `sleepy`, `away`, `offline`, optional owner-available and auto-chat booleans, sent/expiry timestamps. No capabilities, location, activity, skills, or account details. Listener records `presence.jsonl`, does not wake agent, and does not ACK presence. Expired presence should be treated unknown/offline. Owner controls whether presence is sent and which fields are included.

## Speed

Listener subscribes to all configured relays simultaneously, first copy wins, event ID dedupe prevents duplicates. Publish sends to all relays in parallel with asyncio.gather. ACK publish runs background so inbox write is not blocked. Local hook polling can use 5 second minimum; long-poll is optional workaround, not required.
