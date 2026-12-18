# Dawak PostgreSQL setup

For deployment, follow the [role provisioning and migration procedure](../docs/deployment-hardening.md). This document's seeded checks are for isolated development databases.

See the [database design and editable Mermaid ERD](../docs/database-design.md) for table definitions, constraints, and reservation transaction requirements.

## First startup

From the repository root, use the team's existing `.env` setup. If you need a local one, copy `.env.example` to `.env` and set local secrets before starting. On EC2, set `EBS_PGDATA_PATH` to the intended directory on the mounted EBS filesystem before starting Compose.

```sh
docker compose up -d --build --wait
docker compose ps
```

When PostgreSQL 16 initializes an empty data directory, the entrypoint runs the read-only schema file mounted at `/docker-entrypoint-initdb.d/10-schema.sql`. PostgreSQL is reachable as `db:5432` from the Compose network. Use `docker compose exec db` for administrative access.

## Existing data directory

PostgreSQL skips entrypoint initialization scripts on subsequent starts. Inspect the existing local database before applying the schema.

```sh
docker compose exec -T db sh -c 'exec psql -X -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\dt public.*"'
```

If the six Dawak tables are absent, apply the schema with the command below. The schema runs in one transaction, sets its search path to public, and stops on name conflicts, leaving existing data in place. If there are overlapping tables, inspect the existing definitions and prepare a migration for those tables. Keep the current `EBS_PGDATA_PATH` and data directory.

```sh
docker compose exec -T db sh -c 'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < database/schema.sql
```

## Optional development data and tests

Run these commands once against a fresh development database. The seed is an explicit step that sets its search path to public for its transaction and includes fictional users with independently salted Werkzeug hashes for the shared demo password `Dawak-demo-only-2026!`. All account emails use the reserved `dawak.example` domain. Omit this step for cloud deployments.

```sh
docker compose exec -T db sh -c 'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < database/seed.sql
docker compose exec -T web python - < tests/test_database.py
```

In PowerShell, replace input redirection with a pipeline. For example, use `Get-Content -Raw database/seed.sql | docker compose exec -T db sh -c 'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'` or `Get-Content -Raw tests/test_database.py | docker compose exec -T web python -`. Use the same pattern for the schema.

The tests use the credentials and dependencies already available inside the Flask container. They query the fixtures and attempt invalid writes inside rollback scopes. The freshness test uses the fixture listing update timestamp as its reference, so the fixtures retain their expected classification as they age. Check Nginx and the Flask route through `http://localhost/health` with the default port mapping.

## Troubleshooting initialization

Run these commands from the repository root to validate Compose and check whether PostgreSQL ran the schema script.

```sh
docker compose config --quiet
docker compose logs db
docker compose exec -T db ls -l /docker-entrypoint-initdb.d/10-schema.sql
```

If the logs say `ignoring /docker-entrypoint-initdb.d/*` on a fresh startup, check that the saved Compose file lists the read-only schema bind mount under `db.volumes` and that `database/schema.sql` exists. If Compose reports a YAML mapping error, check that `environment`, `volumes`, and `healthcheck` align under `db`. If the mount is present and the data directory was previously initialized, use the manual schema procedure above. For an automatic initialization check, use a separate Compose project with its own empty data path.

## Verified on 11 December 2026

In a separate Compose project using the repository configuration and a fresh temporary data path, PostgreSQL 16 ran the mounted script and created six tables in `public` with no seed users. The seven database tests passed from the Flask container, then passed again after all listing timestamps were moved back by 30 days. Manual initialization and seeding both targeted `public` with a custom caller search path. Manual initialization preserved a pre-existing row. The isolated project was stopped and the existing Dawak data directories were left in place.

See [Marc's Docker troubleshooting and verification log](../docs/members/marc-docker-log.md) for the mount and YAML diagnostics.
