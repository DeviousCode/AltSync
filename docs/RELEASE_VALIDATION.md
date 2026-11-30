# Validation and known behavior

Current Windows companion: **0.7.3**. Addon: **0.6.0**.
Live checks used the preconfigured production service, distinct from staging.

## Verified scope

- 60 Python tests and 11 backend test groups passed before the source-only
  repository cleanup. A targeted UI regression also verifies failed health probes
  retry after 15 seconds and healthy polling returns to the ordinary interval.
- Backend nickname behavior is checked against the Python policy, including
  Unicode, length limits, Full/First/Last name and manual-edit ownership.
- UI tests cover first-run setup gating, explicit server opt-in, game/addon
  readiness, saved drafts, outline movement, tray behavior and monitor DPI changes.
- The owner exercised live Discord OAuth linking, eligible-server discovery,
  installed-app setup and character nickname updates at the permanent endpoint.
- Staging separately exercised voice departure, normal exit, crash recovery and
  manual-name preservation. A forced-crash observation restored after about
  278 seconds; this is an observation, not a universal bound.
- Isolated install/uninstall testing used a separate application ID and verified
  the real application's Windows uninstall registration was unchanged. App
  shortcuts include Uninstall AltSync; saved credentials/settings are retained.
- Source and player-bundle audits reject selected private/runtime files and
  detected credentials. Source archives include a per-file SHA-256 manifest.
  Artifact checksums cover the installer and corresponding source ZIP.

## Known behavior

The optical marker is visible briefly on login/reload. Its position must be
readable on the desktop during capture. Capture stops after confirmation; no
continuous pulse is displayed. An unsuccessful scan stops after 120 seconds.
Use Rescan character and /altsync to retransmit when needed.

One automatic character switch missed the marker despite the game being focused.
Manual reacquisition succeeded. Two later automatic switches and rapid repeated
reloads succeeded. The original cause remains unconfirmed. The maintainer elected
to monitor normal usage and revisit it if it recurs; no speculative detection
change was applied.

The separate stale Backend unavailable label was corrected in 0.7.3. This status
fix does not claim to solve the earlier optical miss.

## Limits of validation

Tests with mocked Discord and synthetic deployed accounts are explicitly separate
from live nickname tests. The source has not had an independent security audit.
The installer is unsigned, and clean-machine testing without Python, extended
memory soak and sustained live multi-user/multi-server usage are not exhaustive.
GitHub Actions runs backend regression checks on source changes. The Windows
release workflow completed successfully for v0.7.3:
https://github.com/DeviousCode/AltSync/actions/runs/46358741293
It built and audited the player, ran the Python tests, exported matching source,
and generated provenance for the installer, source archive and checksum file.
The publication job verified SHA-256 checksums and all three attestations before
publishing. The four public release downloads were independently downloaded and
checked against GitHub asset digests; checksum entries and attested subject hashes
also matched. This establishes the published build provenance, not an independent
security audit or a new live gameplay test of the GitHub-built executable.

Successful free-tier requests are not proof of CPU headroom: some samples exceeded
10 ms. See ../cloudflare/CAPACITY.md. Production-origin voice-exit/termination
restoration has not been separately confirmed to the same extent as staging.

The branded welcome and license pages were visually inspected. The finish page
shares the sidebar design but was not independently inspected interactively.
