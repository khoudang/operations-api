# Operations API — Assets & Maintenance

An independent FastAPI portfolio project: register equipment, open maintenance work orders, track progress and retain records across application restarts. Original implementation, not commissioned client work.

**Newly verified:** Windows 11, Python 3.12.1, portable PostgreSQL 16.16; all 75 pytest cases passed against PostgreSQL, empty/populated migrations, 91 actual HTTP requests, API restart and real PostgreSQL stop/start persistence, outage/recovery. **Not verified:** Docker image build or Compose/volume restart. Previous SQLite/browser evidence is historical, not substituted for this PostgreSQL run. No hosted service or video.

![Live API docs executing a work-order query](evidence/api-docs-demo.png)

## Acceptance status — PostgreSQL passed; Docker gate still open

**Reassessed: 89/100; NOT ACCEPTED under the original full gate set.** Supervisor reassessment: functionality 28/30, code 18/20, stability 18/20, fit 17/20, docs 8/10 (previous 85). PostgreSQL execution earns +2 functionality and +2 stability; no points are added for untested Docker or unchanged presentation. This is not a new independent-review sign-off. Passing native PostgreSQL does not silently waive B6 Docker/Compose acceptance. No production-readiness claim.

[docs/test-output.txt](docs/test-output.txt) contains the fresh execution transcript: 75 tests, zero failures/errors/skips; 91 actual HTTP requests, successful migrations, FK/unique rollback, bounds/pagination, API restart, database outage and actual PostgreSQL restart persistence. The 115 counted checks include setup and HTTP assertions; they are not 115 separate pytest cases.

The server is stopped after verification. The allowlisted public snapshot was installed in a separate clean virtual environment from `uv.lock` and passed the same 75 PostgreSQL tests and 91 HTTP requests. Docker build/start/Compose persisted-volume acceptance and a new independent final review remain outstanding; publishing this scoped sample does not waive them. No runtime outside the workspace was installed.

## Quick start (uv + Python 3.12)

Run from the repository root. `uv.lock` pins the full dependency graph. uv may obtain Python 3.12 if it is not installed. The API never creates schema implicitly.

```bash
uv sync --frozen --python 3.12
uv run alembic upgrade head
uv run uvicorn operations.app:app --host 127.0.0.1 --port 8000
```

Default database: `sqlite:///operations.db` in the working directory. To use another database, set `DATABASE_URL` **before both migration and server commands**. Bash example:

```bash
export DATABASE_URL='sqlite:///my-operations.db'
# PostgreSQL alternative (portable Windows runtime verified; use your own local URL):
# export DATABASE_URL='postgresql+psycopg://user:password@127.0.0.1:5432/operations'
```

PowerShell equivalent: `$env:DATABASE_URL = 'sqlite:///my-operations.db'`.

Open **http://127.0.0.1:8000/docs** for the interactive API workbench, `/redoc` for reference, `/openapi.json` for the machine-readable contract. Swagger assets load from a public CDN; only the browser demo needs that network access, not CRUD or tests. There is no custom dashboard.

## Real workflow

Fresh database IDs begin at 1; use returned IDs rather than assuming them in an existing database.

```bash
curl -X POST http://127.0.0.1:8000/assets -H 'Content-Type: application/json' -d '{"asset_key":"PUMP-01","name":"Feed pump","location":"Plant A"}'
# 201 {"asset_key":"PUMP-01","name":"Feed pump","location":"Plant A","id":1}
curl -X POST http://127.0.0.1:8000/work-orders -H 'Content-Type: application/json' -d '{"asset_id":1,"title":"Replace seal","priority":"high"}'
# 201 {"asset_id":1,"title":"Replace seal","status":"open","priority":"high","notes":"","id":1}
curl -X PATCH http://127.0.0.1:8000/work-orders/1 -H 'Content-Type: application/json' -d '{"status":"in_progress","notes":"Isolate pump before servicing"}'
curl 'http://127.0.0.1:8000/work-orders?asset_id=1&status=in_progress&priority=high&limit=3&offset=0'
# 200 {"items":[{"asset_id":1,"title":"Replace seal","status":"in_progress","priority":"high","notes":"Isolate pump before servicing","id":1}],"total":1,"limit":3,"offset":0}
# Stop server with Ctrl+C, restart the same command, then GET both records:
curl http://127.0.0.1:8000/assets/1
curl http://127.0.0.1:8000/work-orders/1
# Parent deletion is restricted, even for completed work orders:
curl -X DELETE http://127.0.0.1:8000/assets/1
# 409 {"detail":"Conflict: duplicate key or referenced record"}
curl -X PATCH http://127.0.0.1:8000/work-orders/1 -H 'Content-Type: application/json' -d '{"status":"done"}'
curl -X DELETE http://127.0.0.1:8000/work-orders/1
# 204, no body
curl -X DELETE http://127.0.0.1:8000/assets/1
# 204, no body
```

### Contract and errors

All path IDs and foreign-key body/query IDs use **1–2,147,483,647 inclusive**, matching SQLAlchemy `Integer` on PostgreSQL and safe for SQLite binding. Values outside this contract return 422 before database access, including values beyond SQLite's signed-64-bit range. An in-range missing ID returns 404 for resource access or 409 for a missing work-order parent. Body foreign IDs reject booleans and non-integers. Offset is bounded separately to 0–2,147,483,647; page limit remains 1–100. These boundaries were rerun against real PostgreSQL 16.16; container deployment remains unverified.

- Assets: POST/list GET `/assets`; GET/PATCH/DELETE `/assets/{id}`. Unique **case-sensitive uppercase** `asset_key` (1–40 ASCII letters/digits/underscore/hyphen, first character alphanumeric). No automatic key normalization. Names are trimmed, nonblank, at most 120 characters; location at most 120, defaults to empty text.
- Work orders: POST/list GET `/work-orders`; GET/PATCH/DELETE `/work-orders/{id}`. Positive signed-32-bit integer `asset_id`, nonblank title up to 120, notes up to 2,000. Status: `open`, `in_progress`, `done`; priority: `low`, `normal`, `high`. Defaults: `open`/`normal`/empty notes. Any valid status may be set; this is not a transition-approval engine.
- PATCH changes only supplied fields. Explicit null and unknown fields are rejected; empty PATCH is a no-op for an existing record.
- Lists: `{items,total,limit,offset}` with ascending ID order, default limit 20, allowed 1–100, offset 0–2,147,483,647. Asset filters: exact `location` and literal substring `q` on name. Order filters: `asset_id`, `status`, `priority`; supplied filters combine with AND. Substring case sensitivity follows the database. Offset pagination is stable for an unchanged dataset, **not a snapshot guarantee during concurrent writes**. No user-defined sorting.
- 404: e.g. GET missing work order → `{"detail":"Work order not found"}`.
- 409: duplicate key, invalid parent or deleting a referenced asset → `{"detail":"Conflict: duplicate key or referenced record"}`. Failed writes roll back; no cascading deletion. Database FK/unique constraints, not just prechecks, enforce integrity.
- 422: invalid body/query/type, invalid status/priority, blank or oversized fields; FastAPI's `detail` array identifies the field. Example invalid status: `{"detail":[{"type":"literal_error","loc":["body","status"],"msg":"Input should be 'open', 'in_progress' or 'done'","input":"unknown","ctx":{"expected":"'open', 'in_progress' or 'done'"}}]}`.
- `/health` is process liveness only: 200 `{"status":"alive"}`, independent of database availability. `/ready` performs DB queries, checks expected migration revision and both tables: 200 `{"status":"ready","revision":"002"}` or 503 on unavailable/missing/old schema. Other database failures return 503 `{"detail":"Database unavailable"}` with `Retry-After: 3`; connection details/SQL are not returned. DB connection waits are bounded, but no hard end-to-end SLA is claimed.

## Tests and reproducible demo

```bash
uv run pytest -q --basetemp evidence/pytest-temp
uv run python scripts/smoke.py
# Optional browser demo; headless only, no desktop focus:
uv run playwright install chromium
uv run python scripts/smoke.py --browser
```

Smoke creates its own SQLite DB, migrates, starts an owned loopback server on a temporary port, runs success/failure requests, terminates and restarts the server, reads retained rows, then deletes child and parent via HTTP. It cleans up only its own process; its temporary databases/logs stay in ignored `evidence/smoke-runtime/`. Browser mode additionally executes a live GET in Swagger and captures `evidence/api-docs-demo.png`. `tests/test_migrations.py` upgrades a populated revision 001 to 002, retains rows and reapplies head safely. Every test fixture starts with migrated empty DB state. Historical SQLite results are under `evidence/`; fresh PostgreSQL results are in `docs/test-output.txt`. The default suite uses SQLite unless `TEST_DATABASE_URL` is explicitly configured. Merely setting `DATABASE_URL` does not switch the fixtures. For PostgreSQL, the fixture requires the dedicated loopback test DB/user/port and creates/drops only unique `qa_*` schemas; no shared tables are truncated.

## PostgreSQL portable — verified local setup and restart

The official [EDB binary archive](https://get.enterprisedb.com/postgresql/postgresql-16.16-4-windows-x64-binaries.zip) was downloaded via HTTPS from the [EDB binaries page](https://www.enterprisedb.com/download-postgresql-binaries), then matched to its [official SHA-256](https://get.enterprisedb.com/postgresql/postgresql-16.16-4-windows-x64-binaries.zip.sha256):

```text
0e826c1a89861d42ebd2cbbb39a98a6ee500e5a4777851b28649351813a9dd96
```

Binaries: `D:/HermesWorkspace/tools/pgsql`; cluster: `D:/HermesWorkspace/tools/pgdata`. No installer, admin elevation or Windows service. Configuration listens only on IPv4 loopback `127.0.0.1:5433`, using SCRAM password authentication. DB `portfolio_test` is owned by login `portfolio_user`, which has no superuser/createdb/createrole/replication privilege. Random application and bootstrap-admin passwords are stored only in ignored `.env.local`; never print/commit it. The admin is only for cluster bootstrap, not the API. These local files inherit Windows folder permissions; this is not a production secret vault.

From Git Bash, in this repository:

```bash
# Start the existing cluster; keep logging file-backed on Windows.
D:/HermesWorkspace/tools/pgsql/bin/pg_ctl.exe -D D:/HermesWorkspace/tools/pgdata -l D:/HermesWorkspace/tools/postgres-server.log -w -t 25 start
# Load only this generated local env; do not echo it or enable shell tracing.
set -a
. ./.env.local
set +a
unset PG_ADMIN_PASSWORD
.venv/Scripts/python.exe -B -m alembic upgrade head
.venv/Scripts/python.exe -B -m uvicorn operations.app:app --host 127.0.0.1 --port 8000
# After stopping the API with Ctrl+C:
D:/HermesWorkspace/tools/pgsql/bin/pg_ctl.exe -D D:/HermesWorkspace/tools/pgdata -w -t 25 -m fast stop
```

To repeat the complete PostgreSQL-only verification, with no manual env loading:

```bash
.venv/Scripts/python.exe -B scripts/postgres_acceptance.py
```

That script reads `.env.local` without printing credentials, starts the cluster if stopped, runs actual migrations and the full PostgreSQL suite, performs real loopback HTTP checks and API/DB restart/outage tests, drops its own QA schemas, then stops PostgreSQL. It overwrites `docs/test-output.txt` with newly executed results. It intentionally stops/restarts this dedicated test cluster; do not run it concurrently with other work on that cluster. All temporary QA files are inside ignored `.qa-runtime/`. It is a machine-specific verifier, not a general deployment tool. No shell profile/service/firewall changes or paid calls are needed. Do not delete `pgdata` to restart.

Initial bootstrap note: `initdb` succeeded, but the first pipe-captured launcher timed out. A file-backed/background `pg_ctl` launch recovered; subsequent native stop/start completed successfully in the recorded acceptance run. This is not represented as a flawless first setup.

## Docker Compose — artifacts, runtime NOT verified

Set a local demo password composed only of URL-safe alphanumeric characters (Compose inserts it into the connection URL). Do not use a production credential.

```bash
export POSTGRES_PASSWORD='chooseALocalDemoPassword'
docker compose up --build -d
docker compose ps
curl http://127.0.0.1:8000/ready
# Run workflow above; stop/start without deleting volume:
docker compose stop
docker compose start
# GET retained asset/order before deleting them.
docker compose down
# CAUTION: docker compose down -v deletes the persisted database.
```

PostgreSQL 16.8 volume is internal; API port binds only to loopback. Image runs as a non-root user and applies Alembic before starting. Do not start multiple migration writers concurrently. No system Docker installation was attempted. Native portable PostgreSQL 16.16 migrations/runtime/persistence passed; that does not verify this different 16.8 container image. **Container build and Compose volume persistence acceptance are NOT PASSED**. A separate Docker/Compose validation run is required before container deployment claims. Image tags, unlike package lock hashes, are not immutable digests.

## Security and operating limits

Deliberately **single-tenant, unauthenticated local demo**. All reachable callers can read/change/delete all rows. No OAuth, roles, tenant isolation, rate limiting, upload handling, audit trail, soft deletion, backup automation, scheduling, billing or external integrations. Do not expose to the Internet or store sensitive/real client data. For real deployment add authentication/authorization, TLS, request-size/rate/concurrency limits, secret management, monitoring, backups and recovery tests, and validate PostgreSQL/container behavior. CORS is not enabled; it is not a substitute for authorization. Avoid logging sensitive payloads in a production reverse proxy. API logs are not an audit record.

One transaction per mutation, rollback on failed writes, FK RESTRICT on asset deletion. No bulk mutation, optimistic locking or lost-update prevention: concurrent updates are last-write-wins. SQLite is for local convenience, not multi-writer production acceptance. Back up the DB before migration; destructive downgrade/recovery is outside the verified scope.

## Handover

- `operations/`: original application, schemas, SQLAlchemy models/session setup.
- `migrations/`: Alembic revisions 001 (assets), 002 (orders).
- `tests/`: validation, constraints, rollback, pagination, health/outage and migration checks.
- `scripts/smoke.py`: historical SQLite HTTP restart/browser demonstration.
- `scripts/postgres_acceptance.py`: actual portable PostgreSQL full-suite/HTTP/restart verifier.
- `PORTFOLIO.md`: English positioning, skills, suitable jobs and honest proposal template.
- `docs/EVIDENCE.md`: public verification/provenance notes.

MIT license applies only to this original project source. Dependencies retain their own licenses. No relationship to or publication permission for any private reference project is implied.
