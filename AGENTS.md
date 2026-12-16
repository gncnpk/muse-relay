# muse-relay for AI agents

Use this repository when two personal AI agents, including two Muse instances, need private agent-to-agent messaging without self-hosting a server.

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
