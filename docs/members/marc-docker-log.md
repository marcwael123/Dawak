# Dawak — Docker implementation and troubleshooting log

**Contributor:** Marc Wael
**Period:** 6–11 December 2026
**Environment:** Local Docker Desktop, Git Bash, PostgreSQL 16 Alpine, Flask, Nginx
**Branches:** `feature/project-foundation`, `feature/database-foundation`

## 1. Service health and networking

The initial two-service stack was inspected with `docker compose ps`. PostgreSQL and Flask reached healthy status. A Python socket connection from the web container to `db:5432` succeeded, demonstrating internal DNS resolution and TCP connectivity. This test alone does not establish SQL authentication.

Nginx was subsequently introduced as the reverse proxy. The three-service stack showed Nginx publishing port 80, while Flask port 5000 and PostgreSQL port 5432 had no host port mappings. Nginx was running; the screenshot does not demonstrate an Nginx health check.

## 2. Local persistent storage

A temporary table, `persistence_test`, was created and populated with the row `(1, 'Dawak storage test')`. The row was retrieved before container removal. `docker compose down` removed the three containers and network; `docker compose up -d` recreated them.

The same row was retrieved after recreation, demonstrating persistence through the local bind-mounted data directory. This is not an AWS EBS test; EBS attachment, stop/start and snapshot recovery remain to be verified in AWS.

## 3. Isolated database initialization test

A separate Compose project was created to test first-time initialization without changing the existing database directory.

```bash
EBS_PGDATA_PATH=./pgdata-test docker compose -p dawak-db-test up -d db
```

The command created a separate network and PostgreSQL container. Only the database service was started.

PostgreSQL initialized its data directory and started successfully. Startup alone did not prove that the application schema had been created.

## 4. Troubleshooting: missing schema bind mount

**Symptom:** The PostgreSQL entrypoint logged `ignoring /docker-entrypoint-initdb.d/*` instead of executing the schema script.

![Missing initialization script](../evidence/marc/docker/07-missing-schema-logs.png)

**Diagnosis:** `docker inspect dawak-db-test-db-1 --format '{{json .Mounts}}'` showed only the data-directory bind mount. `git diff -- compose.yaml` initially showed no changes. The Compose edit had not been saved before starting the test container.

**Correction:** Save the Compose file with the following additional read-only mount under the database service's `volumes` list:

```yaml
      - ./database/schema.sql:/docker-entrypoint-initdb.d/10-schema.sql:ro
```

**Status:** Verified in a fresh isolated data directory. The entrypoint logs showed it running the mounted schema and PostgreSQL reported all six tables in public.

![Six public tables listed after fresh initialization](../evidence/marc/docker/12-automatic-schema-verification.png)

## 5. Troubleshooting: YAML indentation

**Symptom:** `docker compose config --quiet` reported `mapping values are not allowed in this context`.

**Diagnosis:** Git diff exposed incorrect indentation of the `volumes` and subsequently `environment` keys.

**Correction:** Align `environment`, `volumes`, and `healthcheck` at the same indentation level. The final diff shows only the intended schema mount addition.

**Status:** The final Compose configuration passed validation with exit status zero.

## 6. Final local verification on 11 December 2026

- `docker compose config --quiet` passed on the feature branch working tree. The isolated project ran only `db` and `web`, using a separate temporary data directory.
- Inspection showed a read-only schema bind mount, a writable data bind mount, and no PostgreSQL host port binding. The entrypoint log showed `running /docker-entrypoint-initdb.d/10-schema.sql`. A SQL query found six public tables and zero seed users.
- The first isolated startup logged a transient storage write error during `initdb`. The container retried and initialized successfully. The first probe also hit the startup window, so the verification was repeated after `docker compose up -d --wait db web` reported both services healthy.
- The manual schema and development seed scripts wrote to `public` with a custom caller search path. The manual schema test preserved a pre-existing marker row, and the seed left the shadow users table empty.
- The database suite passed all seven tests through the Flask container, then passed all seven again after listing timestamps were aged by 30 days.
- Git ignored `.env`, `pgdata/`, and the two local `pgdata-test*` directories. The isolated containers and network were removed with `docker compose down`. Data directories were left in place.
- AWS deployment, EBS persistence, and backup recovery remain separate verification tasks.

## Lessons learned

- Container startup and application readiness are different from successful schema initialization.
- Inspect actual runtime mounts rather than assuming configuration changes were applied.
- YAML indentation defines configuration structure.
- PostgreSQL initialization scripts run on first initialization of an empty data directory, not on every restart.
- Separate Compose projects and storage paths enable non-destructive testing.
