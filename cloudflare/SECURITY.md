# Backend security implementation

This document describes implemented controls and their limits. It is not an
independent security audit or a safety certification.

## Implemented controls

- Bot and OAuth credentials are Worker secrets; the player contains only a public
  service origin and an opaque device credential protected with Windows DPAPI.
- D1 stores SHA-256 hashes of high-entropy device tokens and session identifiers.
- OAuth uses independent short-lived state/polling claims, hashed at rest.
  Atomic transitions reject callback/activation replay. Identity comes from
  Discord's authorized API response, not a client-submitted user ID.
- Eligible servers require a verified bot installation, live user membership,
  bot permission and hierarchy checks before the user opts in. Explicit operator
  blocks remain enforced; discovery does not enable player synchronization.
- Account mutation locks, session generations and increasing request sequences
  reject stale companion updates. A persisted intent supports recovery after an
  uncertain Discord PATCH. Manual nickname edits are protected by observation
  and a fresh check immediately before mutation.
- Request bodies are capped at 4096 bytes. Identity fields, selected formats,
  server count and control-route pacing are validated. OAuth address throttles
  store a hash derived from the incoming client address.
- Credential-bearing client redirects are disabled; Worker redirects are manually
  handled and unexpected redirects rejected.
- HTTP interactions verify Ed25519 signatures, timestamps and replay IDs before
  processing authorized commands.
- Hosted diagnostics avoid credentials, OAuth claims and request bodies. Local
  companion logs include character names; see ../PRIVACY.md.

## Limits and reporting

Discord has no atomic nickname compare-and-swap. An external edit in the final
GET-to-PATCH interval remains possible; AltSync locks cannot serialize other bots.
Database/network outages can delay restoration despite persisted retries.
Locks expire after 180 seconds; normal outbound calls have bounded timeouts.

Application throttles do not prevent an account's Worker request quota from being
exhausted. CPU and database budgets require monitoring; measured requests have
occasionally exceeded the nominal free CPU allowance. Multiple simultaneous live
users/servers and extended outages have not been exhaustively validated.

Do not put credentials, private account rows, callback URLs containing OAuth
codes, or logs containing personal details in public issues. Use the repository's
private vulnerability reporting feature if enabled; otherwise ask the maintainer
for a private reporting channel without publishing exploit details or secrets.

The backend uses Cloudflare platform APIs without a third-party runtime package.
Development tools retain their own licenses. See the root LICENSE and
THIRD_PARTY_NOTICES.md; the project license does not relicense dependencies.
