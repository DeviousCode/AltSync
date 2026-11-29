# Contributing

AltSync is open source under AGPL-3.0-only. Preserve the SushiCode attribution,
official LICENSE, and third-party notices when contributing or redistributing.

## Development

Windows x64 and Python 3.12+ with Tk are used for the companion. Install
requirements-test.txt in a virtual environment and run:

```bat
python -m unittest discover -v
```

For the backend, use Node 22+ and run in cloudflare:

```text
npm ci
npm run typecheck
npm test
```

Use an independent development Worker/database and private local configuration.
Never deploy a pull request into the standard hosted service. Use consenting users
and approved test servers for live tests; restore nicknames afterward. The local
benchmark uses mocked Discord and does not establish live Discord throughput.

## Changes and reports

- Explain the behavior changed and how it was checked. Distinguish unit/mock
  tests from deployed or user-observed live results.
- Keep Python and TypeScript nickname policy consistent through the shared
  behavioral tests, including ownership and manual-edit protection.
- Preserve bounded capture and capture-stop behavior. Do not introduce recurring
  optical pulses, game-memory reading or automated gameplay input.
- Use a separate installer test AppId and group. A custom install directory alone
  does not isolate Windows uninstall registration; see BUILD_WINDOWS.md.
- Report the application version, Windows display scaling, steps taken and
  relevant error text. Review/redact logs before attaching them.
- Never include bot tokens, OAuth secrets/codes, device credentials, personal
  account data, private configuration or unredacted logs in an issue or commit.

See PRIVACY.md to understand the data flow and SECURITY.md for vulnerability
reporting. GitHub workflows build artifacts without publishing a release or
deploying a backend automatically.
