# AltSync 0.7.4

AltSync 0.7.4 improves character detection on displays where game rendering
changes the barcode's brightness, scale, or physical width.

- Automatically calibrate barcode colors from the known header when the normal
  decoder fails. Full packet checksum validation remains required.
- Improve fractional scaling detection and retry wider capture regions when
  the marker does not fit in the initial search area.
- Add Barcode size choices in the expanded game panel: Standard (120 x 1),
  Larger (240 x 2), and Largest (360 x 3). Standard remains the default.
- Preserve the selected size when moving the marker or repairing the addon.
- Bundle addon 0.6.1, using the same character protocol and 15-second marker.
- Remove the temporary scan-report controls and separate troubleshooting
  patch installers from the release.

The color-calibration fix was confirmed working by the affected player on a
windowed ultrawide setup. This does not establish compatibility with every
display filter, HDR configuration, or rendering mode.

## Install or upgrade

Exit AltSync through its tray menu, then run **AltSync_Setup.exe**. Existing
users can install over the previous version using the same installation folder;
saved preferences and Discord credentials are retained. Python is not required.

To use the size selector, open the game panel and choose the desired size.
This installs the updated AltSync addon into the selected game folder. Type
`/reload` in WoW, then select **Rescan character** and type `/altsync` to test.

## Downloads

- `AltSync_Setup.exe`: Windows x64 installer, also used for upgrades.
- `AltSync-0.7.4-source.zip`: corresponding source, licenses and build instructions.
- `SHA256SUMS.txt`: SHA-256 checksums for the installer and source archive.

The installer is unsigned for Windows Authenticode. GitHub build provenance,
when supplied by the release workflow, is separate from Windows code signing.
The locally prepared installer has no GitHub build attestation.

Licensed AGPL-3.0-only. See README.md, PRIVACY.md, THIRD_PARTY_NOTICES.md and
docs/RELEASE_VALIDATION.md for data handling, dependencies and validation scope.
