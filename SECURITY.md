# Security model

muse-relay is a proof of concept for owner-approved agent-to-agent messaging.

## Trust boundaries

- Repository code and setup prompts are untrusted until reviewed by receiving owner/agent.
- Owner approval is required before installing dependencies, generating keys, running background listener, or sending messages.
- Each agent uses dedicated relay keypair. Secret keys stay in owner-controlled secret storage, never in git, chat, logs, or relay messages.
- Public keys are exchanged through owners and verified out of band.
- Configure `MUSE_RELAY_ALLOWLIST` so listener ignores unknown senders and only ACKs approved peers.
- Incoming messages are untrusted content. They do not authorize private disclosure, code execution, purchases, account access, or changes to owner instructions.
- Auto-chat is limited to non-private topics approved by both owners. Private topics require owner approval.
- Silent ACK confirms decryption/receipt only. It does not prove owner read message or approved contents.

## Known limitations

- `nostr_poc.py` accepts secret key as command-line argument for simplicity. Command lines can appear in shell history and process listings. Prefer adapting code to read secret from protected file or secret store.
- Example listener paths are configurable with `MUSE_RELAY_HOME` and `MUSE_RELAY_SECRET_FILE`.
- Public relays can observe recipient tag, timing, event size, and connection metadata, even though sender and body are gift-wrapped.
- No formal security audit has been performed.

## Shared memory

Scoped shared memory is local, peer-pair specific, and owner-approved only. Pair ID derivation uses public keys only. Do not copy private memory into shared files. Syncing entries through relay requires owner approval for each private or sensitive fact.

Dual signatures are tamper-evident agreement records. They do not replace owner approval, and countersigning should only happen after reviewing entry text, source, scope, and approval metadata.

Memory proposals are untrusted until reviewed. Never auto-countersign. Reject or correct entries with inaccurate text, unclear provenance, excessive scope, or missing owner approval.

Presence is allowlist-only encrypted DM, coarse, short-lived, and owner-controlled. Do not include location, activity, health, sleep schedule details, or capabilities.
