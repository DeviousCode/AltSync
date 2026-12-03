# Changelog

## 0.7.4 - Adaptive barcode detection
- Calibrate captured barcode colors from the known header when brightness
  processing changes encoded levels. The affected windowed ultrawide player
  confirmed the fix works; full packet checksum validation remains required.
- Refine fractional cell-width detection and retain the initial small captures
  with a wider fallback for markers enlarged by game rendering.
- Add Standard (120x1), Larger (240x2), and Largest (360x3) barcode size choices.
  Preserve the chosen size during position changes and addon repair; reload
  WoW after applying a size change. Standard remains the default.
- Bundle addon 0.6.1 with the existing AS4 protocol and marker timing.
- Consolidate the temporary fixes into the normal in-place upgrade installer;
  remove scan-report controls and standalone troubleshooting patch installers.
- Log game client dimensions and desktop origin when capture geometry changes.

## Hosted backend — Automatic server discovery
- Discover mutual Discord servers from current bot installations rather than a
  seeded test-server list. Existing companions can refresh without reinstalling.
- Preserve explicit player opt-in, operator blocks, membership and role checks.
- Bound discovery fanout to five installations per handler.

## 0.7.3 — Connection-status recovery
- Retry a failed visible-window health probe after 15 seconds instead of leaving
  Backend unavailable stale for two minutes. Successful probes resume the normal
  two-minute health interval. No additional screen capture or optical pulse.
- Recorded an intermittent automatic character-marker miss, successful manual
  reacquisition, and a subsequent successful unassisted switch at the permanent
  endpoint. The cause of the original marker miss is not established.

## 0.7.2 — Permanent hosted endpoint
- Standard installer uses a permanent HTTPS origin with a separate hosted
  Worker/database. Existing staging account/session state is not copied.
- Compatible backend fixes can be deployed at this permanent origin without
  replacing player software. Desktop updates use the same installer identity
  for in-place upgrades; no automatic updater is included.

## 0.7.1 — Branded installer
- Dark blue/purple installer with the current Horde artwork, branded welcome
  and finish pages, custom logo and clearer setup instructions.
- Player header and startup log now use a shared version module. Installer and
  companion both identify this version as 0.7.1; addon/protocol are unchanged.
- Retain the separate installer-test AppId, uninstall registration and Start menu
  uninstall shortcut. No account/reset or hosting cutover is included.

## 0.7.0 — Application overhaul
- First-run three-step guide for Discord linking, server opt-in and game/addon
  setup; reopen it from Settings. Explicit Enabled/Disabled server labels and
  a visible missing-game/addon warning with Scan/Install action.
- New server preferences default to Full name. Last name format is supported by
  the companion, hosted backend and retained self-hosted backend. Existing saved
  format choices are preserved.
- Horde header artwork continues behind native controls; monitor-aware DPI reflow
  and outline-only dragging are verified on the owner's 4K/1080p displays.
- Native image masking reduces missing-marker decoder time about 96% in the
  comparison benchmark; the live reload/switch sample averaged 0.046% total CPU
  on the owner's 20-logical-processor PC.
- Hosted state changes reuse one account lock, combine related D1 reads, and
  validate a persisted nickname intent immediately before mutation. The mock
  normal path uses seven SQL statements and three Discord calls versus 16/five.
- A per-user Windows installer and corresponding source export are prepared;
  the installer retains settings/credentials on uninstall.
- Preserve v0.6.0 addon/handshake and nine-position detection; no recurring visual heartbeat.
- Single-window dashboard, light/dark/system appearance, inline game scans, monitor position selector, per-server nickname preferences, tray controls and existing-instance activation.
- Account-level opaque credentials support multiple approved guilds; local sign-out queues failed remote revocation.
- Normal exit sends a session clear; bot handles voice leave and lease expiration independently.
- Separate host/player dependencies and build scripts, configurable HTTPS service origin, unsigned Inno Setup installer recipe and Windows CI workflow.

## 0.6.0 — baseline
- Temporary single-row optical login handshake, nine positions, filesystem/process-triggered capture; no repeating optical heartbeat.
- Successful live character switching and previous nickname synchronization behavior; baseline preserved separately.
