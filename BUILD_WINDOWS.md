# Build the Windows installer

The player application is Windows x64, uses a per-user installation, and requires
no Python installation on a player's computer. This source also retains the
optional self-hosted backend, which is not bundled into the player installer.

## Build requirements

- Windows 10/11 x64.
- Python 3.12 or newer, including Tcl/Tk and the Python launcher.
- Inno Setup 6.7.4, from the official upstream distribution.
- Git for the source export; Node 22+ for backend checks only.
- Internet access to install Python/npm dependencies.

The current local bundle was built with Python 3.14.0, PyInstaller 6.22.3 and
Inno Setup 6.7.4. The build script reuses or creates .venv-build. Inno's compiler
can be supplied with ISCC, installed in its standard Program Files location,
or extracted in per-user portable mode under
%LOCALAPPDATA%/SushiCode/BuildTools/InnoSetup6. Follow the compiler's license
terms for your use; it is not included with the player.

## Choose the public origin and build

```bat
set "ALTSYNC_PUBLIC_URL=https://your-configured-host.example"
BUILD_WINDOWS.bat
```

Set ALTSYNC_PUBLIC_URL to your own deployment, such as https://altsync.example.com
or your development Worker's workers.dev origin. The reference build default
is defined in prepare_release.py. For the retained local host explicitly set
ALTSYNC_PUBLIC_URL=http://127.0.0.1:8765. Root service.json remains localhost
for direct source development and is replaced by the public build config only
inside the player bundle.

Outputs:

- release/AltSync_Setup.exe — unsigned Windows installer.
- release/SHA256SUMS.txt — SHA-256 checksums.
- dist/AltSync/AltSync.exe and its _internal directory — portable player runtime.

The script installs companion dependencies, collects their license texts,
prepares the public origin, builds with PyInstaller, compiles the Inno installer,
and writes its checksum using Python. Discord bot tokens, OAuth client secrets,
server databases and backend-only Python dependencies are excluded from the
player bundle.

## Prepare corresponding source

After reviewing and staging the intended source files in Git:

```bat
python tools/audit_release.py --bundle dist/AltSync
python tools/export_source.py --output release/AltSync-0.7.4-source.zip
python tools/write_checksums.py --output release/SHA256SUMS.txt release/AltSync_Setup.exe release/AltSync-0.7.4-source.zip
```

The source export contains tracked source and generated dependency notices,
not .git, private deployment configuration, environments, caches, logs or builds.
No GitHub upload or release publication is performed by these commands.
The GitHub Actions Windows workflow builds and attests these files. A matching
version tag (for example v0.7.4) also publishes them as a GitHub Release after
checksum and provenance verification. Manual workflow runs produce artifacts only.

## Validation

Installer smoke builds MUST use a separate application identity and Start menu
group. Installing a test copy of the normal release installer into another
directory does not isolate its Windows uninstall registration: the AppId is
shared, so removing that test can remove the real player's listing.

Compile an isolated installer with the compiler's command-line defines:

```bat
ISCC.exe /DMyAppId=SushiCode.AltSync.InstallerSmoke /Obuild /FAltSync_InstallerSmoke installer\AltSync.iss
```

Use an empty test install directory, `/NOICONS` and a separate
`/GROUP="AltSync Installer Smoke"`. Verify both the temporary uninstall entry's
removal and preservation of the real `SushiCode.AltSync_is1` entry afterward.
The normal installer adds an Uninstall AltSync shortcut to its Start menu group.

Automated install/uninstall validation was performed in an isolated custom
directory without launching the player or modifying WoW. All 1,009 installed
runtime files matched the build; uninstall preserved five existing credential/
settings files. This is separate from a fresh player's interactive installation
and from running on a machine with no Python installed.

Before public release, validate the installed application through Discord linking,
character recognition, voice entry/departure, exit and restoration. Verify
minimize/reopen, monitor transitions, settings, normal uninstall, and startup.
Uninstall removes its own matching startup entry and retains saved settings,
credentials and any addon already copied into the user's game folder.
It does not operate or remove other addons.

The executable and installer are unsigned. Extended memory soak, sustained live
multi-user/multi-server resource usage and clean-machine testing are not exhaustive.
See docs/RELEASE_VALIDATION.md for the measured scope and known behavior.

## Source checks

```bat
python -m pip install -r requirements-test.txt
python -m unittest discover -v
```

The suite covers barcode colors and scaling, explicit server opt-in, game/addon
readiness, nickname formatting, session recovery, and the dashboard. The managed local shell blocks the loopback socket required to initialize
asyncio test loops. Local validation runs 63 synchronous tests; four asynchronous
tests remain blocked there. The GitHub Python 3.12 workflow uses ordinary
unittest discovery. In cloudflare,
run npm run typecheck and npm test; benchmark:mock is an offline simulation
with mocked Discord only.

Local operational archives and older builds are excluded from the source tree.
Saved credentials remain in current-user DPAPI storage, not in the repository
or installer. See PRIVACY.md for what is read, transmitted and stored.
