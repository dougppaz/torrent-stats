# Project state

## Decisions

| ID | Decision | Rationale | Status | Date |
| --- | --- | --- | --- | --- |
| AD-001 | Info hash normalization does not require `torf` for magnet URIs | Users supply info hashes directly (40-char hex or 32-char base32), handled via base32 decoding and hex validation without `torf` dependency | active | 2026-11-09 |
| AD-002 | `/metrics` exposes the reconciliation backlog as `reconciliation_queue_size` - gauge, no labels, help text `Info hashes waiting in the reconciliation queue` | Dashboards and alerts bind to the metric name; `_size` matches `TaskQueueService.size()` and a `queue=` label would force every query to carry it | active | 2026-12-05 |
