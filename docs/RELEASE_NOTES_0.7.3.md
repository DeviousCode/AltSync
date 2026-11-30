Install **AltSync_Setup.exe**. It includes the Windows companion, its runtime,
and the WoW addon. Follow the setup guide to connect Discord, enable your
servers, and select your WoW installation. Python is not required.

The companion updates Discord nicknames from a bounded optical character
handshake. Servers where both you and the bot are members are discovered by
the hosted backend. Each server starts disabled until you enable it. The bot
needs Manage Nicknames and a role above the member's highest role; Discord
does not allow bots to rename server owners.

This installer is built by this repository's GitHub Actions workflow. It remains
**unsigned for Windows Authenticode**: the build attestation establishes GitHub
build provenance and is not a Windows publisher certificate or a security audit.
SmartScreen may display a warning. Builds are not claimed byte-for-byte reproducible.

Included downloads:

- `AltSync_Setup.exe`: Windows x64 installer.
- `AltSync-0.7.3-source.zip`: corresponding source and build dependency notices.
- `SHA256SUMS.txt`: SHA-256 checksums of the installer and source archive.
- `AltSync-build-attestation.json`: signed Sigstore build-provenance bundle.

Verify the downloaded installer with PowerShell:

```powershell
Get-FileHash .\AltSync_Setup.exe -Algorithm SHA256
```

Compare that hash with `SHA256SUMS.txt` from this release. With GitHub CLI:

```sh
gh attestation verify AltSync_Setup.exe --repo DeviousCode/AltSync
```

Source is licensed AGPL-3.0-only. See the repository's README, PRIVACY.md,
THIRD_PARTY_NOTICES.md, and validation documentation for implementation details,
data handling and known limitations. Current users can install over their
existing installation after exiting the companion; no reinstall is required
solely for compatible hosted-backend fixes.
