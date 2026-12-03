# Validation and known behavior

Current Windows companion: **0.7.4**. Addon: **0.6.1**.

## 0.7.4 verification

- 63 synchronous Python tests passed, covering decoding, fractional scaling,
  color calibration, marker sizes/positions, installation, session policy,
  and the offline dashboard. Four asynchronous self-hosted backend tests
  could not run locally: the managed shell blocks the loopback socket that
  Python's event loop creates. They remain in ordinary CI test discovery.
- Backend TypeScript typechecking and all 12 backend tests passed. Discord is
  mocked in these tests; this is separate from live nickname verification.
- The executable built for 0.7.4 recovered the same checksum-valid identity
  from all three complete marker captures supplied by the affected player.
  The other 15 cropped regions did not produce valid identities.
- The owner reports the player confirmed live detection working with the
  color-calibration fix. The exact display/game setting responsible for the
  brightness transform is unknown; this is not universal display-mode testing.
- The packaged application identifies itself as 0.7.4, retains the size
  selector, and excludes the temporary scan-report module and controls.
- The offline dashboard was exercised on three native monitors and inspected
  visually. First-run setup, saved drafts, tray behavior, monitor DPI changes,
  and size selection remain covered.
- Source/player audits passed. The source archive includes a per-file SHA-256
  manifest; release checksums identify the installer and matching source ZIP.

## Installer validation scope

The standard per-user installer was compiled with its existing AltSync AppId,
which supports in-place upgrades. Normal installation requires exiting AltSync.
A separate smoke identity isolates testing from the real uninstall entry.

The full isolated install test reached Windows integration, then rolled back
because this managed environment denies Start menu and uninstall-registry writes.
The payload-only test omitted those blocked integration steps and passed:
all 1,009 runtime files, license/notices and dependency licenses matched the
build, and settings/credential sentinels were preserved. This does not establish
a fresh-machine installation or the complete Windows registration/uninstall
cycle for 0.7.4.
Prior 0.7.3 isolated install/uninstall validation is historical evidence only.

## Known behavior

The optical marker appears for 15 seconds on login/reload or `/altsync`.
Its position must be readable on the desktop during capture. Capture stops
after confirmation; unsuccessful scans stop after 120 seconds. There is no
recurring visual heartbeat. Use Rescan character and `/altsync` to retransmit.

Sizes are nominal addon sizes: game rendering can scale their physical width.
Changing a size installs the updated addon into the selected game directory;
reload WoW afterward. Standard (120 x 1) remains the default.

An earlier intermittent automatic marker miss remains distinct from the
confirmed brightness-shift failure. It was not proven to have the same cause.
The separate stale backend-health label was fixed in 0.7.3.

## Retained backend evidence and limits

Earlier production checks covered OAuth linking, server discovery and nickname
updates. Staging separately exercised voice departure, normal exit, crash recovery
and manual-name preservation. One forced-crash restoration took about 278 seconds;
that observation is not a universal recovery bound. Production restoration has
not been revalidated to the same extent as staging for this release.

The installer remains unsigned. No independent security audit, exhaustive clean
machine testing, extended memory soak, or sustained live multi-user workload is
claimed. Compatible backend code was not changed for this release. Free-tier
request success is not proof of CPU headroom; see ../cloudflare/CAPACITY.md.

The locally prepared 0.7.4 installer has no GitHub build attestation. A tagged
GitHub Actions release builds and verifies its own assets. The previously
verified 0.7.3 run is historical and does not attest this binary:
https://github.com/DeviousCode/AltSync/actions/runs/46358741293
