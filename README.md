# SushiCode AltSync

**Your character. Your Discord identity. Automatically in sync.**

Windows companion **0.7.4** | World of Warcraft Forever addon **0.6.1** |
[AGPL-3.0-only](LICENSE)

AltSync updates your nickname in selected Discord servers to match the character
you are playing. A short in-game optical handshake identifies the character.
The Windows companion sends that identity to the hosted backend, which manages
nicknames through Discord's API.

This repository contains the companion, addon, Cloudflare backend, retained
self-hosted backend, installer source, and automated tests.

## Install and connect

1. Download `AltSync_Setup.exe` from this repository's Releases when available.
2. Follow the app's setup guide to connect Discord and enable your servers.
3. Scan or browse for your Forever installation, then confirm addon installation.
4. Enable AltSync in WoW, join Discord voice, and log into a character.

The installer connects to its preconfigured hosted backend automatically.
See [network destinations](PRIVACY.md#network-requests) to inspect a build's origin.
Players do not enter backend URLs, Discord user/server IDs, or bot credentials.

Each server switch shows **Enabled** or **Disabled**. Choose Full name, First name,
Last name, or Automatic in nickname settings; new preferences use Full name.
Minimizing keeps synchronization active. Actual exit requests nickname restoration.
The setup guide can be reopened from Settings.

Servers where both you and the AltSync bot are members appear automatically.
After adding the bot to another server, click the refresh arrow beside Discord
servers and enable the new server. Missing nickname permissions or role hierarchy
are shown beside that server; there is no fixed test-server list.

If the character is not detected, keep the marker position visible, select
**Rescan character**, then type `/altsync` in WoW. The marker has nine positions.
The expanded game panel includes a **Barcode size** selector. Try
**Larger (240 x 2)** or **Largest (360 x 3)**, then type `/reload` in WoW to load
its updated addon. Select **Rescan character** and type `/altsync` to test.
The default remains **Standard (120 x 1)**. Detection automatically handles
supported fractional scaling and calibrates brightness-shifted barcode colors.
See [known behavior and validation](docs/RELEASE_VALIDATION.md).

## What does it access?

The companion reads small screen regions around possible marker positions during
a bounded detection window. It watches game-folder change notifications and
checks process/window information to know when to look. It sends the confirmed
character name/realm, session information, and chosen preferences to the backend.

It does not read game-process memory, chat logs, SavedVariables contents, Discord
messages, or voice audio. Automatic scans do not save or upload screen captures.
Local diagnostic logs can contain character names.

Read [PRIVACY.md](PRIVACY.md) for local files, network destinations, backend storage,
and links to the implementation. Public source makes inspection possible; it is
not a guarantee about an arbitrary binary or a claim of an independent audit.

## Review the code

| Area | Implementation |
| --- | --- |
| Addon handshake | [AltSync.lua](addon/AltSync/AltSync.lua) |
| Screen capture and decoding | [capture_windows.py](capture_windows.py), [positions.py](positions.py), [session_bridge.py](session_bridge.py) |
| File notifications and session updates | [handshake.py](handshake.py), [companion.py](companion.py), [backend_session.py](backend_session.py) |
| UI and local credential protection | [dashboard.py](dashboard.py), [secure_store.py](secure_store.py) |
| Hosted account and nickname operations | [index.ts](cloudflare/src/index.ts), [discord.ts](cloudflare/src/discord.ts) |
| Nickname policy shared behavioral tests | [core.py](core.py), [policy.ts](cloudflare/src/policy.ts), [policy.test.ts](cloudflare/test/policy.test.ts) |
| Installer and build | [AltSync.iss](installer/AltSync.iss), [BUILD_WINDOWS.bat](BUILD_WINDOWS.bat) |

## Build and verify

See [BUILD_WINDOWS.md](BUILD_WINDOWS.md). Windows x64, Python 3.12+ with Tk, and
Inno Setup 6 are required to build the installer. Players do not need Python.

```bat
BUILD_WINDOWS.bat
```

Set `ALTSYNC_PUBLIC_URL` to your own HTTPS backend, for example
`https://altsync.example.com`, or `http://127.0.0.1:8765` for local self-hosting.
The reference build default is defined in `prepare_release.py`.
The output is `release/AltSync_Setup.exe`. Provide the matching source ZIP and
`SHA256SUMS.txt` alongside distributed builds.

The installer is currently unsigned. Checksums identify a particular published
artifact; builds are not claimed to be byte-for-byte reproducible. GitHub Actions
runs backend regression checks on source changes. The installer workflow builds the published source, creates build attestations,
and verifies checksums and provenance before publishing a matching version tag
as a GitHub Release. See the release workflow run for its actual result.

## Development and hosting

```bat
python -m pip install -r requirements-test.txt
python -m unittest discover -v
```

Inside `cloudflare`, run `npm ci`, `npm run typecheck`, and `npm test`.
`npm run benchmark:mock` exercises concurrent synthetic accounts with mocked
Discord; it does not contact live Discord or deploy infrastructure.

- [Cloudflare deployment and rollback](cloudflare/DEPLOYMENT.md)
- [Backend capacity and performance](cloudflare/CAPACITY.md)
- [Security implementation](cloudflare/SECURITY.md)
- [Contributing](CONTRIBUTING.md)
- [Updates and compatibility](docs/UPDATES.md)

The self-hosted Gateway backend remains in `bot.py`. Use `START_ALT_SYNC.bat`
for the host and `START_COMPANION.bat` for source development. Root `service.json`
defaults to localhost; the build embeds the public origin separately. Do not run
self-hosted and hosted nickname writers for the same active profiles.

## License

Copyright (C) 2026 SushiCode. Licensed under the
[GNU Affero General Public License v3.0 only](LICENSE).
Preserve attribution and provide corresponding source with binary distributions
as required by the license. See [third-party notices](THIRD_PARTY_NOTICES.md)
for dependency and artwork notices. AltSync is not affiliated with Blizzard
Entertainment or Discord.
