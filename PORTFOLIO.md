# Upwork portfolio copy

## Title
Operations API — Persistent Asset & Maintenance Backend

## Description
I built an independent FastAPI backend for registering equipment and managing linked maintenance work orders. It includes relational constraints, validated create/read/update/delete endpoints, filtered pagination, safe conflict handling, Alembic migrations and OpenAPI documentation. Automated tests cover success paths, invalid inputs, missing records, duplicate keys, relationship restrictions and database readiness failures. A real HTTP scenario verifies SQLite persistence after terminating and restarting the application, with a headless browser demonstration of the live API documentation.

The implementation uses SQLAlchemy and includes PostgreSQL connection support plus Docker/Compose deployment artifacts. SQLite behavior was previously executed on Windows. A new portable PostgreSQL 16.16 run passed all 75 tests and 91 actual HTTP requests, including migrations, real database outage/recovery and API/PostgreSQL restart persistence. Containers remain unverified. This is an original portfolio project, not paid client work, a production deployment or a multitenant/authenticated platform.

## Skills
Python 3.12; FastAPI; REST API design; Pydantic; SQLAlchemy 2; relational data modeling; SQLite; Alembic; pytest; HTTPX; OpenAPI; transaction safety; Playwright headless browser testing. PostgreSQL/psycopg native runtime and migration testing; Docker Compose configuration is included, with container runtime verification outstanding.

## Suitable job groups
- Small inventory, equipment and maintenance CRUD backends.
- FastAPI endpoint validation, error-contract and integration-test work.
- Relational schema/migration handovers and local API prototypes.
- Existing API persistence or pagination improvements.

Not evidence of enterprise authorization, production PostgreSQL operations, high-throughput tuning, multitenant isolation or complete CMMS scheduling capability.

## Honest proposal template (not sent)
Hello [client name],

Your [asset/work-order workflow] is close to an independent FastAPI project I built: [link supplied after publication/review]. The demo covers persistent relational CRUD, validation, filtering, safe relationship errors and reproducible tests. I can start by confirming your record fields, deletion rules, access requirements and deployment environment, then deliver one tested end-to-end workflow before expanding scope.

For your project I propose: (1) agree the API/schema and acceptance examples, (2) implement and test the workflow plus migrations, and (3) hand over setup instructions and an execution report. My portfolio verifies local Windows SQLite and portable PostgreSQL, including schema upgrades and restart persistence. Container configuration is included but not runtime-validated. If your target is Docker or a hosted environment, I would make a real target-environment smoke/migration run an explicit delivery gate rather than claiming it already passed.

Could you share [existing schema or anonymized example] and clarify [who may delete an asset with work history]?

## Scope estimate (planning range, not a quote)
For a similarly narrow two-resource, single-tenant API with agreed fields and no auth/integrations: approximately 3–5 working days, including tests and handover; deployment validation and feedback may change this. Authentication/roles, import/export, third-party systems, production operations and migration of unknown legacy data require separate discovery and estimate. No promised earnings, delivery guarantee or invented performance metrics.
