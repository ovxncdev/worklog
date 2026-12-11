# Database schema

PostgreSQL is the only persistent store. The schema is defined twice, on
purpose: as SQLAlchemy models (what the application works with) and as
Alembic migrations (what is actually applied to a database). A test fails
if the two ever disagree.

- Models: `backend/src/worklog/modules/auth/models.py` (`User`) and
  `backend/src/worklog/modules/tasks/models.py` (`Task`)
- Shared columns: `backend/src/worklog/core/models.py`
- Migrations, in `backend/alembic/versions/`:
  `20261207_0846_98a550ccac49_create_users_and_tasks.py` and
  `20261207_2351_c41d7e9a2b60_add_tasks_owner_completed_at_index.py`

```
users 1 ──────< tasks
        owner_id → users.id   (ON DELETE CASCADE)
```

## users

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | `uuid` | no | `gen_random_uuid()` | Primary key |
| `email` | `varchar(254)` | no | | Normalized; unique |
| `password_hash` | `varchar(255)` | no | | Encoded hash only, never a password |
| `is_active` | `boolean` | no | `true` | |
| `created_at` | `timestamptz` | no | `now()` | |
| `updated_at` | `timestamptz` | no | `now()` | Refreshed by the ORM on update |

| Constraint / index | Rule |
| --- | --- |
| `pk_users` | Primary key on `id` |
| `ix_users_email` (unique index) | No two users share an email |
| `ck_users_email_normalized` | `email = lower(email)` and contains no whitespace |
| `ck_users_email_not_blank` | `email` is not empty |
| `ck_users_password_hash_not_blank` | `password_hash` is not empty |

## tasks

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | `uuid` | no | `gen_random_uuid()` | Primary key |
| `owner_id` | `uuid` | no | | Foreign key to `users.id` |
| `title` | `varchar(200)` | no | | Not blank |
| `description` | `text` | yes | | |
| `status` | `varchar(20)` | no | `'todo'` | `todo`, `in-progress`, `done` |
| `priority` | `varchar(20)` | no | `'medium'` | `low`, `medium`, `high` |
| `created_at` | `timestamptz` | no | `now()` | |
| `updated_at` | `timestamptz` | no | `now()` | Refreshed by the ORM on update |
| `completed_at` | `timestamptz` | yes | | Set exactly when `status` is `done` |

| Constraint / index | Rule |
| --- | --- |
| `pk_tasks` | Primary key on `id` |
| `fk_tasks_owner_id_users` | `owner_id` must be an existing user; deleting the user deletes the task |
| `ck_tasks_status_valid` | `status` is one of the three allowed values |
| `ck_tasks_priority_valid` | `priority` is one of the three allowed values |
| `ck_tasks_title_not_blank` | `title` contains at least one non-whitespace character |
| `ck_tasks_completed_at_matches_status` | `completed_at` is set if and only if `status = 'done'` |
| `ck_tasks_completed_at_not_before_created_at` | `completed_at >= created_at` |
| `ix_tasks_owner_id_created_at` | Index on `(owner_id, created_at)` |
| `ix_tasks_owner_id_completed_at` | Index on `(owner_id, completed_at)`; added by the second migration |

`varchar(200)` enforces the maximum title length.

## Decisions

**Unique normalized emails.** The application normalizes an address
(surrounding whitespace removed, lowercased) whenever it is assigned to
`User.email`. The database does not trust that: `ck_users_email_normalized`
rejects any address that is not lowercase or contains whitespace. Because
only normalized addresses can be stored, the plain unique index on `email`
is a unique index on the normalized address. This was chosen over a
functional index on `lower(email)` because the stored value is then always
the canonical one, and lookups by email use an ordinary index.

**UUID primary keys.** Random version 4 UUIDs, generated in Python so the
id is known before the row is written, with `gen_random_uuid()` as the
database default for rows inserted outside the ORM. Ids are not guessable
and reveal nothing about how many users or tasks exist. The cost against
sequential integers is larger keys and less index locality, which does not
matter at this scale.

**Status and priority as `varchar` plus `CHECK`.** Not native PostgreSQL
`ENUM` types. Adding or renaming a value is then an ordinary migration that
replaces a check constraint, where a native enum cannot drop a value
without recreating the type. In Python they are `StrEnum` classes
(`TaskStatus`, `TaskPriority`).

**`completed_at` if and only if done.** The requirement was that a
completion date exists only when the status is done. The constraint is
deliberately stricter in the other direction too: a done task must have a
completion date. Completion analytics and the forecast count tasks by
`completed_at`, so a done task without one would silently vanish from them.
Reopening a task therefore has to clear `completed_at` in the same update.

**Timestamps in UTC.** Every timestamp column is `timestamptz`, which
stores an absolute instant (internally UTC) whatever offset it was written
with. Every connection sets `timezone=UTC` (see `core/database.py`), so
values are always read back as timezone-aware UTC datetimes. Naive
`timestamp` columns are not used anywhere.

**One clock.** `created_at` and `updated_at` both come from the database's
`now()`, never from the application's clock, so they cannot disagree
because of clock drift between containers. `updated_at` is refreshed by the
ORM (`onupdate`) on each update it issues. There is no database trigger for
it: one more moving part was not justified while every write goes through
the ORM. SQL run by hand must set `updated_at` itself.

**Deleting a user deletes their tasks** (`ON DELETE CASCADE`). A task has
no meaning without its owner, and this guarantees no orphaned rows. Account
deactivation, which keeps the data, is what `is_active` is for.

**Indexes.** `ix_tasks_owner_id_created_at` serves the main query, one
user's tasks ordered by creation date; its leading column also covers
lookups by `owner_id` alone, including the cascade on user deletion.

`ix_tasks_owner_id_completed_at` on `(owner_id, completed_at)` serves the
forecast's query, one user's completions inside a date range, and can
answer it from the index alone. It was added in M5 by its own migration
(`c41d7e9a2b60`), after the forecast had been benchmarked without it; see
[forecast-performance.md](forecast-performance.md). Its cost is a little
extra work on every insert and every change of `completed_at`.

**Models reference each other by name.** `Task.owner` and `User.tasks`
cross the module boundary. Each side names the other class as a string, and
`worklog/models.py` imports every model so the names resolve. Business code
in one module still reaches another module only through its service layer.

**Migrations are frozen.** The migration writes the allowed status and
priority values out literally rather than importing the Python enums. A
migration records one historical change and must keep producing the same
schema after the application code moves on.

## Working with migrations

```powershell
# Apply all migrations (also happens automatically on `docker compose up`)
docker compose run --rm migrate alembic upgrade head

# Show the current revision
docker compose run --rm migrate alembic current

# Undo the most recent migration. For this first migration that DROPS both
# tables and all their rows.
docker compose run --rm migrate alembic downgrade -1
```
