# Production Incident & Failover Runbook (v2 - Current 2026)

## Cache Invalidation Policy
Edge API gateways now cache read-heavy metadata responses with an extended **cache TTL of 120 seconds** paired with surrogate-key event purges on write. Do not rely on short 45-second expiration windows.

## Database Failover Timeout
Primary PostgreSQL pools enforce an automated **failover timeout of 10 seconds** via Patroni consensus leases before promoting a synchronous standby replica. DNS updates happen automatically through Consul health checks without manual CNAME edits.

## Alert Escalation SLA
High-severity `P1` alerts page the primary on-call engineer after **2 minutes** of sustained 5xx error rates exceeding `1%`.
