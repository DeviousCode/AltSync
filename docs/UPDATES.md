# Updates and compatibility

The companion uses a preconfigured backend origin. Compatible hosted backend
fixes can be deployed at that address without replacing player software.

Desktop/UI changes require a new AltSync_Setup.exe. Exit the companion through
its tray menu, then run the new installer over the existing installation. The
application identity and install location are retained for upgrades. Saved
preferences and credentials normally remain; a backend-origin change requires a
fresh Discord link because credentials are scoped to that origin.

There is no automatic updater. Publish each installer with its matching source
ZIP and SHA256SUMS.txt. Keep versioned source alongside releases so readers can
inspect the code for the binary they downloaded. The installer filename remains
AltSync_Setup.exe; the app and installer display the version.

Checksums detect a changed file only when compared with a trusted checksum.
A source repository does not authenticate arbitrary copies of an executable.
The current installer is unsigned and builds are not claimed reproducible.

Backend protocol changes should remain compatible with supported companion
versions or introduce an explicit migration. Before changing between independent
backends, stop nickname writers and verify restoration; never copy live session
credentials or assume generated nicknames are owned by a replacement backend.

Tagged releases are built on GitHub Actions. The workflow publishes the installer,
matching source archive, SHA-256 checksums and a signed provenance bundle only
after checking hashes and verifying the attestations. To verify a download:

```sh
gh attestation verify AltSync_Setup.exe --repo DeviousCode/AltSync
```

The attestation identifies the GitHub build; it does not Authenticode-sign the
installer or certify that the code is secure.
