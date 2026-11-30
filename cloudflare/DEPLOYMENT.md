# Cloudflare deployment

Operators can host an independent backend and build the companion with their own
ALTSYNC_PUBLIC_URL. This guide uses https://altsync.example.com as an example;
replace it with a hostname you control. The player's origin is preconfigured.

## Isolated infrastructure

| Resource | Standard service | Development |
| --- | --- | --- |
| Worker | altsync | altsync-test |
| D1 database | altsync-db | altsync-test-db |
| Origin | https://altsync.example.com | operator's workers.dev address |
| Cron | once per minute | once per minute |

Use new databases for independent deployments. Do not deploy over unrelated
Workers, databases, routes or websites. Configurations in this repository are
templates; actual database IDs and private local configuration are excluded.

1. Run `npm ci`, `npm run typecheck`, and `npm test` in this directory.
2. Copy wrangler.jsonc to ignored wrangler.local.jsonc for development, or copy
   wrangler.production.example.jsonc to ignored wrangler.production.local.jsonc.
3. Create the named D1 database using Wrangler and enter its ID in that local
   configuration. Set APPLICATION_ID, DISCORD_PUBLIC_KEY and PUBLIC_ORIGIN for
   your Discord application and hostname.
4. Apply migrations to that database using `npx wrangler d1 migrations apply
   DATABASE_NAME --remote --config YOUR_LOCAL_CONFIG`.
5. Deploy with `npx wrangler deploy --config YOUR_LOCAL_CONFIG`.
6. Configure DISCORD_BOT_TOKEN, DISCORD_CLIENT_SECRET and INTERNAL_SECRET with
   `npx wrangler secret put SECRET_NAME --config YOUR_LOCAL_CONFIG`. Enter values
   in the hidden prompt. Use a cryptographically random internal secret.
7. Configure the HTTPS custom domain only for the new AltSync hostname.

Server discovery uses the bot's current Discord installations and verifies the
linked user's live membership, bot permissions and role hierarchy. No guild seed
or manual server ID entry is required. Installing the bot authorizes discovery;
each player must still explicitly enable synchronization for each server.
`approved_guilds` records verified installations; setting `enabled=0` explicitly
blocks a server and discovery never overrides that block. There is no public
administrative endpoint. Existing seeded entries are harmless but no longer
control which installed servers are discoverable.

Discovery batches at most five installations per handler and uses authenticated
internal fanout for larger sets. The current deployment supports fewer than 200
bot installations; it reports an error rather than silently truncating at that
boundary. Larger verified bots need paginated discovery before expansion.

## Discord application

Register `<PUBLIC_ORIGIN>/oauth/callback` as an OAuth redirect. For example, the
callback is https://altsync.example.com/oauth/callback. Retain localhost/test
redirects if those deployments still need them.

Invite the bot with Manage Nicknames, position its role above members it manages,
and allow access to the relevant voice channels. Discord cannot rename server
owners or members above the bot in the role hierarchy.

OAuth requests identify and guilds scopes. Users connect through the companion,
see their mutual installed servers, and opt in without entering user or guild IDs.
The backend verifies membership and bot eligibility independently.

The retained self-hosted bot receives slash commands through the Gateway.
The Worker also implements signed HTTP interactions, including replay protection
and deferred replies, but configuring the Discord application's Interactions
Endpoint URL changes application-wide command delivery. Coordinate that change
with retirement of the old Gateway command handler; do not activate both blindly.

## Sessions and API

The backend preserves /health, /account, /account/server, /state and the
/oauth/start, /oauth/callback, /oauth/poll, /oauth/select, /oauth/revoke routes.
Hosted /health advertises session_protocol=1. Clients first acquire /session,
then attach its opaque identifier and monotonically increasing sequence to /state.
The retained local host keeps its original state contract.

Character changes send immediately; unchanged session renewal adapts between
60, 120 and 240 seconds according to active account count. Lease expiry is three
renewal intervals plus 60 seconds. Actual companion exit sends an empty state.
Minimizing does not end the session. Cron handles expiration and persisted retry.

Scheduled work rotates at most 60 eligible profile pairs per minute, with two
profiles per authenticated reconciliation request. More profile pairs lengthen
the detection interval. See CAPACITY.md for resource and latency limitations.

## Updates and rollback

Keep matching source and installer artifacts for each version. Compatible Worker
fixes can be deployed at the permanent origin without reinstalling players.
Desktop changes require an updated installer and support in-place upgrades.

Before changing between hosted and self-hosted deployments, exit companions and
verify nickname restoration or wait for lease/retry completion. Do not copy active
sessions, device credentials or nickname ownership between databases. A stored
generated nickname is not automatically proof that a new backend owns it.

Back up D1 and configuration before schema changes. Use the previous Worker
deployment for code rollback only when its schema is compatible. Never restore
active ownership data blindly. Keep rollback artifacts private if they contain
accounts, credentials or user state.

See SECURITY.md, CAPACITY.md and ../docs/RELEASE_VALIDATION.md for implementation
controls, measured scope and known limitations. Deployment tools do not require
an account billing upgrade, and the project does not automatically enable one.
