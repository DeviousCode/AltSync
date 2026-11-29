# Capacity and performance

These are measurements and planning assumptions, not a service-level guarantee.
The standard backend runs on Cloudflare Workers/D1 and polls Discord voice state.

## Request behavior

Active-session renewals adapt to concurrent account count: 60 seconds for up to
30 accounts, 120 seconds for 31–60, and 240 seconds beyond 60. Character changes
send immediately. A visible companion window checks health every two minutes;
after a failed probe it retries after 15 seconds. A minimized window skips health
checks. Control requests such as linking and preference changes add traffic.

Cron runs once per minute and rotates through at most 60 eligible profile pairs,
dispatching reconciliation in groups of two. Each unchanged profile check reads
the current Discord member and voice state; it does not rewrite the nickname.
More than 60 pairs lengthen the voice-check interval. A user with several enabled
servers has several pairs.

Crash recovery waits for lease expiry (three renewal intervals plus 60 seconds)
and the next reconciliation/retry. Normal companion exit requests restoration
immediately. Neither is a promise of recovery during a service outage.

## Observed desktop cost

Short samples on one 20-logical-processor Windows PC:

| Scenario | Mean total-machine CPU | Mean resident memory |
| --- | ---: | ---: |
| Game closed, visible | 0.016% | 71 MiB |
| Confirmed character, visible | 0.016% | 52 MiB |
| Confirmed character, minimized | 0.015% | 52 MiB |
| Optimized reload/switch window | 0.046% | 52 MiB |

Samples lasted one to three minutes, not an extended leak test. Lower-core-count
machines will show a higher total CPU percentage for the same work. Synthetic
missing-marker decoding improved from about 21.5 ms to 0.83 ms per 512x128 region.
Capture and window ownership checks are additional work. Detection stops after
confirmation and unsuccessful capture windows are bounded to 120 seconds.

## Backend observations and limits

After optimization, the normal one-guild mutation path in local mock tests used
seven SQL statements and three Discord requests, versus the earlier 16/five.
SQL statement counts are not billed D1 row counts. Unchanged renewals made no
mock Discord calls and did not PATCH nicknames.

Recent sampled permanent-origin state requests used 4–6 ms CPU. Other live
samples included 9 ms changes, 10 ms restoration, and an 18 ms server-setup request.
The latter exceeds the nominal free 10 ms allowance despite succeeding. Do not
infer free-tier compliance for every workload from successful responses.

For planning, 30–40 users playing eight hours per day on one server were estimated
at roughly 30,000–40,000 daily Worker requests including previously observed
background account usage and room for transitions. This depends on concurrency,
window visibility, switches and retries; it is not a measured 30-day workload.

Extreme 100-user/all-day/multiple-server use can approach request limits and
exceed database-write allowances. Indexed updates count additional D1 writes.
The model in ../tools/capacity_model.py is only an estimate, and some transition
terms conservatively reflect earlier routing. Measure actual Worker CPU,
D1 rows scanned/written, outbound requests and rate-limit errors for your use.

Reference limits checked November 29, 2026:
[Workers limits](https://developers.cloudflare.com/workers/platform/limits/) and
[D1 pricing](https://developers.cloudflare.com/d1/platform/pricing/).
No paid plan or automatic billing upgrade is enabled by the application.
