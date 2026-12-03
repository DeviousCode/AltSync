# Privacy and data flow

This describes the code in this repository. A differently built executable or a
separately operated backend may behave differently; review its source/operator
policy as well. This is an implementation description, not an independent audit.

## On the player's computer

| Access | Purpose and implementation |
| --- | --- |
| Bounded desktop screen regions | Find the addon's encoded character marker in up to nine positions. Initial regions are at most 512x128 pixels; a fallback pass allows up to 2048x128 for markers enlarged by game rendering. [positions.py](positions.py), [session_bridge.py](session_bridge.py) |
| Process names/executable paths and window information | Locate the selected game, detect Discord, and check window visibility/marker ownership using ordinary Windows APIs. [capture_windows.py](capture_windows.py), [companion.py](companion.py) |
| Directory change notifications beneath the selected game's WTF directory | Trigger a bounded scan after writes; the watcher receives change signals, not file contents. [handshake.py](handshake.py) |
| Known installation locations | Find candidate WoW executables and Interface/AddOns directories. [game_install.py](game_install.py) |
| Selected addon directory | Copy/repair the bundled AltSync.lua and AltSync.toc after confirmation, and check installed addon presence/version. [game_install.py](game_install.py), [dashboard.py](dashboard.py) |
| Windows appearance/startup settings | Follow system theme and support the user's optional Start with Windows preference. [dashboard.py](dashboard.py) |

The screen is scanned temporarily on startup, file-change/manual triggers, login
and reload attempts. Capture stops when identity is confirmed. An unsuccessful
window is bounded to 120 seconds. Regions are ordinary desktop captures, so an
overlapping application may be present in those pixels; the decoded marker is
checked for game-window ownership before acceptance.

The companion's capture path does not save image files or upload screen pixels.
The separate offline developer UI smoke test saves mock-dashboard
screenshots for layout validation; it is not a player background capture feature.

The application does not read game-process memory, SavedVariables contents, chat
logs, Discord messages, voice audio, or a Discord password. It does not inject code
into the game or automate gameplay input.

## Local storage

Normal profile directory: `%LOCALAPPDATA%\SushiCode\AltSync`.
The isolated development profile uses its CloudflareTest subdirectory.

- `credentials.dat`: opaque AltSync device credential, display label and backend
  origin, encrypted with current-user Windows DPAPI. This is not a Discord
  user-account token or password.
- `settings.json`: readable preferences such as game executable path, theme,
  marker position and setup completion.
- `pending-revocations.dat`: DPAPI-protected revocation information when unlinking
  could not reach the backend immediately.
- `logs/companion-session.log`: local diagnostics that can include character
  names, game PID, marker geometry, timing and host nickname acknowledgements.
  Logs rotate at about 128 KB with one backup. Startup-error logs can include
  local filesystem paths. Inspect/redact these before sharing them.
- `host.dat`, when using the separate self-hosted bot: operator-only encrypted
  bot/application credentials. Normal hosted players do not need this file.

See [secure_store.py](secure_store.py) and [companion.py](companion.py).
Uninstall preserves profile files and the already-installed game addon. A source
repository cleanup does not erase a player's saved account data.

## Network requests

The player sends HTTPS requests to the backend origin configured in its build.
Inspect `_internal/service.json` beside the installed executable to see that
bundle's origin. Source runs use root `service.json`; builds use
`ALTSYNC_PUBLIC_URL` with the reference default in [prepare_release.py](prepare_release.py).
The optional `ALTSYNC_SERVICE_ORIGIN` runtime override is handled by
[host_endpoint.py](host_endpoint.py). Independent operators should configure their
own origin, for example `https://altsync.example.com`. These addresses are public
connection destinations, not credentials. Requests carry
the opaque AltSync credential, confirmed character name/realm, session ID/sequence,
and relevant account/server preferences. The player does not send capture pixels,
process lists, arbitrary game files or local logs to that backend.

The companion opens Discord authorization in the user's browser. The backend
requests the OAuth `identify` and `guilds` scopes to learn the authorized Discord
identity and discover server memberships. OAuth access tokens are used during
that exchange and not persisted by the hosted backend. See
[backend_session.py](backend_session.py), [companion.py](companion.py), and
[index.ts](cloudflare/src/index.ts).

Cloudflare and Discord necessarily receive connection information such as the
requesting address and normal HTTPS metadata under their own service policies.
AltSync's OAuth throttle stores a hash derived from the incoming address. This
does not make the request anonymous to Cloudflare or Discord.

## Hosted persistent data

The D1 schema and routes store only data needed for account authorization and
nickname/session management, including:

- Discord user ID/display label and enabled/approved server IDs.
- Hashes of high-entropy device/session credentials and revocation/session state.
- Confirmed character/realm, session expiry and request sequence.
- Per-server format/override, original nickname, last generated nickname,
  ownership/manual-edit suppression, last observed voice boolean, and retries.
- Temporary hashed OAuth state/polling claims and discovered guild memberships.
- Rate-limit counters, replay identifiers and scheduler/lock metadata.

The backend reads Discord guild/member/role information and whether a linked
member has a voice state. Voice entry/departure is used for nickname policy;
no audio is collected. It sends nickname PATCH requests when a change is needed.
See [discord.ts](cloudflare/src/discord.ts) and the [schema](cloudflare/migrations/0001.sql).

Unlinking revokes the device credential, disables synchronization and attempts
restoration. It is **not automatic erasure of all stored account/profile rows**.
Those records can remain for ownership/recovery. The current public API does not
offer a full account-data deletion workflow; contact the service operator for
deletion. Expired OAuth/throttle/replay records are pruned by scheduled maintenance.
Cloudflare's own backups/log retention are separate from application pruning.

## Reviewing a download

Use the source archive corresponding to the displayed app version. Compare the
installer with its published SHA256SUMS.txt, inspect the code paths above, or build
your own copy using [BUILD_WINDOWS.md](BUILD_WINDOWS.md). Hashes identify the
published file; they do not prove that a file is harmless. No code signing,
independent audit or bit-for-bit reproducible-build claim is made here.
