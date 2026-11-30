# Backend validation

See [validation and known behavior](../docs/RELEASE_VALIDATION.md) and
[capacity/performance](CAPACITY.md) for the current summary.

Automated TypeScript tests use real Worker handlers and SQLite-backed SQL with
mock Discord responses. They verify authenticated sessions, stale requests,
nickname ownership/restoration, manual edits, unset original nicknames,
independent server preferences, revocation, retry timing, scheduler rotation,
interaction signatures/replay rejection, and Python/TypeScript policy parity.

The 100-user local benchmark covers confirmations, 1,000 character switches,
unchanged renewals, a simulated Discord outage and restoration afterward. These
are synthetic tests, not measurements of 100 live Discord members.

Live staging tests covered normal OAuth linking, automatic eligible-server
discovery, character changes, voice-departure restoration, normal exit, crash
recovery and manual-name preservation. A separate deployed synthetic test covered
100 accounts with no guilds: all 200 session/empty-state requests succeeded.
Those synthetic deployed accounts were removed after testing.

On the permanent endpoint, normal OAuth linking/server selection and character
nickname updates were observed. Two consecutive automatic character switches
and rapid repeated reloads succeeded after one earlier missed optical handshake.
The original miss was not conclusively explained and has not been declared fixed.

## Automatic server discovery update

All 12 backend test groups and TypeScript checking pass locally. The new mocked
Discord/real SQLite test starts without approved guild seeds, discovers multiple
installations, excludes non-members and missing bots, preserves explicit blocks,
shows permission/hierarchy problems, keeps all new choices disabled, and verifies
bounded authenticated fanout. New installations appear on refresh without OAuth
relinking. Discord outages remain errors rather than empty server lists.

Deployed to the isolated test Worker and production Worker. Staging health was
verified over HTTPS. No saved linked local account was available for a live
production account-list check; user confirmation of the new server is pending.
