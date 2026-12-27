# Production Incident & Failover Runbook (v1 - Legacy 2024)

## Cache Invalidation Policy
Edge API gateways cache read-heavy metadata responses with a **cache TTL of 45 seconds**. During schema migrations, engineers must issue a manual purge across regional POPs because stale entries survive up to 45 seconds.

## Database Failover Timeout
Primary PostgreSQL read/write connections configure a **failover timeout of 30 seconds** before promoting the warm standby replica in `us-east-1`. Manual operator approval is required before switching DNS CNAME records.

## Alert Escalation SLA
High-severity `P1` alerts page the primary on-call engineer after **10 minutes** of sustained 5xx error rates exceeding `2%`.
