# CLI Task Queue Clearing Command (`python -m torrent_stats tasks clear`)

**Approved**: 2026-11-29 - user: "vamos criar um comando no cli para limpar toda fila de tasks"

## Problem

Operators and administrators currently lack a convenient CLI utility to purge or clear the entire task queue (e.g. when cleaning up stale states or resetting task queues in development or staging environments). Deleting all tasks requires direct database access or custom scripts.

When this ships, operators can run `python -m torrent_stats tasks clear` to instantly delete all task documents from the task database (`torrent_stats_tasks`), reporting the count of cleared tasks and exiting with status 0.

## Shape

This builds upon `argparse` in `torrent_stats/interfaces/cli.py` and `TaskRepository` / `CouchDBClient` targeting `couchdb_settings.couchdb_tasks_db_name`.

1. CLI Parser -> adds `tasks` group -> adds `clear` action.
2. `tasks clear` -> connects to tasks database (`torrent_stats_tasks`) -> iterates over task documents -> deletes all non-design documents -> prints summary of cleared count -> exits 0.

```mermaid
sequenceDiagram
    participant Operator as CLI Operator
    participant CLI as cli_main() (`torrent_stats/interfaces/cli.py`)
    participant DB as CouchDBClient (tasks db)
    Operator->>CLI: python -m torrent_stats tasks clear
    CLI->>DB: get_db() (torrent_stats_tasks)
    DB-->>CLI: doc IDs
    CLI->>DB: delete documents (excluding _design)
    CLI-->>Operator: "Cleared N tasks successfully." (exit 0)
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | CLI tasks group and `clear` action handler in `torrent_stats/interfaces/cli.py` |
| stored data | All task documents deleted from `torrent_stats_tasks` database |
| readers / CLI | New CLI command `python -m torrent_stats tasks clear` |

```mermaid
erDiagram
    CLI ||--o{ TaskRepository : "purges task documents"
```

New: `tasks` subparser and `clear` command in `torrent_stats/interfaces/cli.py`. One-way constraints: none.

## Surface

None - nothing consumed outside

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| CLI `tasks clear` command | Subparser command deleting all task documents from `torrent_stats_tasks` | Database drop/recreate (rejected: cleaner to delete documents and preserve database/design docs). |

- Nothing else in this change is hard to reverse

## Criteria

### S1: CLI Tasks Clear Command (P1)

As an operator, I want to run `python -m torrent_stats tasks clear` to purge all task documents from the task queue.

**Acceptance Criteria**

1. WHEN `python -m torrent_stats tasks clear` is executed THEN the system SHALL connect to the tasks database (`torrent_stats_tasks`), delete all task documents (excluding design documents starting with `_`), print a success message indicating the number of cleared tasks, and exit with status `0`.
2. WHEN `python -m torrent_stats tasks clear` executes when zero tasks exist in the database THEN the system SHALL print that 0 tasks were cleared and exit with status `0`.

## Out of scope

| Excluded | Why |
| --- | --- |
| Selective task clearing (e.g. clear only failed or pending tasks) | Initial requirement is to clear the entire task queue. |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Target database for tasks clear | `torrent_stats_tasks` (`couchdb_settings.couchdb_tasks_db_name`) | Correct database housing task documents | y |

**Open questions:** none - all resolved or logged above.

## Differences from the source

None - matches requested CLI task queue clearing functionality.

## Sources

- User prompt - binding - CLI command to clear the entire task queue.
