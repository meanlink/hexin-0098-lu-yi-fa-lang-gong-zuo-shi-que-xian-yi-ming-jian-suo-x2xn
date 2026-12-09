# Persistent state

SQLite uses WAL and foreign keys. Each successful command writes one runtime event inside the same transaction as its domain changes. The audit process appends a deterministic digest to its ordered event chain without storing request bodies.

`reconciliation_ledger` is append-only: search inserts a row whenever it refuses a stale translation or signed caption and never updates or deletes one. A unique content digest makes the same refusal idempotent under retries, so the review history cannot be lost or duplicated. Refused claims and captions themselves remain in their versioned tables together with their withdrawal reasons.

The storage process creates a consistent SQLite backup and checks its integrity before atomically replacing `latest.snapshot`. Copy it outside the active volume before removing the volume. Restore to a separate database while the service is stopped, open the copy and run `PRAGMA integrity_check` before switching the configured path.

Schema initialization applies the root domain schema once. Ordered migration files are named by their intended application order and are applied under a write lock.
