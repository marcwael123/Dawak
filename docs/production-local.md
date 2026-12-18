# Dawak production-local implementation

Verified on 17 December 2026 in `feature/production-deployment` from `10c6f63`. This was a loopback-only stack at `https://127.0.0.1:8443`. For later AWS records, see the [submission evidence register](submission/evidence-index.md).

Marc prepared the Dockerfile, base Compose and Nginx configuration, placeholder-only environment template, ignored local override, TLS material, Docker network, database storage and restricted role. Codex reused the existing secrets, corrected the TCP health probe and Nginx template, built and ran the isolated stack, verified the controls below and prepared the handover. Marc retains ownership of AWS deployment and acceptance evidence.

## Reproduce locally

Run from this worktree. Use Docker Compose 2.24.4 or later for `!override`. Keep the local override in every Compose command. The base file publishes the production edge ports and expects Linux TLS and ACME paths. Verify the override binds only loopback, the selected ports and subnet are available, and the storage source exists and is empty. Supply a generated session key, separate operator and runtime passwords, and a placeholder S3 bucket in the ignored local environment.

~~~powershell
$compose = @('-p', 'dawak-production-local', '-f', 'compose.yaml', '-f', 'compose.local.yaml')
docker compose @compose config --quiet
docker compose @compose up -d --wait db
Get-Content -Raw database/provision-runtime.sql |
    docker compose @compose exec -T db sh -c 'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
if ($LASTEXITCODE -ne 0) { throw 'Runtime provisioning failed' }
docker compose @compose exec db sh -c 'exec psql -X -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
~~~

In Linux Bash, the equivalent commands are:

~~~bash
compose=(-p dawak-production-local -f compose.yaml -f compose.local.yaml)
docker compose "${compose[@]}" config --quiet
docker compose "${compose[@]}" up -d --wait db
docker compose "${compose[@]}" exec -T db sh -c 'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < database/provision-runtime.sql
docker compose "${compose[@]}" exec db sh -c 'exec psql -X -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
~~~

Stop at any failed command. In the interactive PostgreSQL prompt run `\password dawak_app` and enter the value of `DB_APP_PASSWORD` twice, then enter `\q`. The database health probe checks the schema and operator login. Web's readiness probe verifies the runtime login and grants. Start web first and wait for readiness, then bootstrap the administrator using the operator role from `.env`. The example assumes `POSTGRES_USER=dawak_user`. The bootstrap command prompts for passwords.

~~~powershell
docker compose @compose build web
docker compose @compose up -d --no-deps --wait web
docker compose @compose run --rm --no-deps web flask --app app bootstrap-admin --db-user dawak_user --email admin@example.invalid --full-name 'Local Synthetic Admin' --phone '+201234567890'
docker compose @compose up -d --no-deps --wait nginx
curl.exe --cacert local-tls/fullchain.pem --fail https://127.0.0.1:8443/ready
pwsh -NoProfile -File scripts/test-production-local.ps1
~~~

~~~bash
docker compose "${compose[@]}" build web
docker compose "${compose[@]}" up -d --no-deps --wait web
docker compose "${compose[@]}" run --rm --no-deps web flask --app app bootstrap-admin --db-user dawak_user --email admin@example.invalid --full-name 'Local Synthetic Admin' --phone '+201234567890'
docker compose "${compose[@]}" up -d --no-deps --wait nginx
curl --cacert local-tls/fullchain.pem --fail https://127.0.0.1:8443/ready
~~~

Use a development certificate with an IP SAN for `127.0.0.1`, and bindings `127.0.0.1:8082:80` and `127.0.0.1:8443:443`. In the ignored override use `ports: !override` and `volumes: !override` for Nginx. Mount the local Nginx config directly at `/etc/nginx/conf.d/default.conf`, local ACME files at `/var/www/acme`, and local certificate files at `/etc/dawak/tls`. The local config mirrors the production upstream and uses the fixed HTTPS redirect authority `127.0.0.1:8443`. For a new local config, copy the contents of `nginx/default.conf`, replace the redirect authority placeholder with `127.0.0.1:8443`, and replace the HTTPS server-name placeholder with `127.0.0.1`. Keep image tag `dawak-web:production-local` in that override and use `EBS_PGDATA_PATH=./pgdata-test-production` only for the intended isolated stack. Use simulated storage for S3-dependent workflow tests.

## Evidence index and results

The numbered records continue from Step 59. [Terminal evidence](evidence/marc/production-local/59-67-terminal.txt) contains selected sanitized command output. No new screenshots were captured.

| Step | Objective and reproduction command | Observed result |
| --- | --- | --- |
| 59 | `docker compose @compose config --quiet`; `git check-ignore .env compose.local.yaml local-tls/privkey.pem pgdata-test-production/PG_VERSION` | Pass. Configuration validated and all four paths were ignored. |
| 60 | Use `psql -Xq -v ON_ERROR_STOP=1 -c '\password dawak_app'` inside the isolated database container as operator. Test from the web container using Psycopg with `host=db` and the runtime password. | Pass. The initial non-interactive prompt read empty input. Loopback TCP inside that PostgreSQL container used trust, so it did not prove password authentication. Repeated with two nonempty lines fed to the in-container prompt and checked from web over the bridge. Correct runtime password succeeded, incorrect password failed, and six public tables were present. Compose now checks `-h db` so its probe also uses bridge TCP authentication. |
| 61 | `docker compose @compose up -d --build --wait --wait-timeout 90`; `docker exec dawak-production-local-nginx-1 nginx -t`; `docker port dawak-production-local-web-1`; corresponding checks for db and nginx. | Pass. Gunicorn ran as `appuser`. Web and db reported healthy. Nginx ran with working HTTP and HTTPS and has no image health probe. Flask and PostgreSQL had no host port mapping. A separate temporary Nginx invocation rendered the production template and passed `nginx -t`. |
| 62 | `curl.exe -sS -o NUL -w '%{http_code} %{redirect_url}' http://127.0.0.1:8082/health`; `curl.exe --cacert local-tls/fullchain.pem -i https://127.0.0.1:8443/health`; repeat against `/ready`, with `-H 'Host: invalid.example'`, and with forged forwarded headers. | Pass. Redirect 308 to 8443. Verified TLS 1.2 and negotiated TLS 1.3. Trusted-host rejection 400. Valid Host with forged forwarded host/scheme and SSL stayed usable through Nginx. Verified nosniff, DENY and referrer policy. The legacy handshake failed in the Python client; that also reflects client protocol restrictions. |
| 63 | `docker exec -i dawak-production-local-web-1 python -` with a Psycopg probe. Run `flask --app app bootstrap-admin` via Flask's CLI runner with synthetic prompts. Send HTTPS GET/POST to `/register/patient` and `/login` with a certificate-trusting cookie-aware client. | Pass. Runtime denied permanent and temporary DDL, CREATE ROLE, DELETE, policy alteration and admin insertion. Web received neither operator settings nor static AWS credentials. Bootstrap created one local admin and refused the runtime role. Patient registration and login redirected successfully. Missing CSRF returned 400. Session cookie had Secure, HttpOnly and SameSite=Lax. A piped Windows CLI prompt had failed first; the CLI runner completed the same command with controlled input and no password output. |
| 64 | `python -m unittest discover -s /tests -v` in the rebuilt image. Repeat with `-p test_final_workflows.py -v` and `DB_APP_USER=dawak_app`. | Pass. **77 tests in 10.429s**, zero failures/skips. **3 workflows in 1.360s** with runtime grants. Temporary PostgreSQL 16 used an internal Docker network and tmpfs. `dawak` was initialized and seeded, `dawak_bootstrap` initialized without users, and `dawak_uninitialized` left empty. Temporary containers and network were removed. Workflows include pharmacy registration and approval, catalog, inventory, search, reservation confirmation, rejection, completion, atomic stock and concurrent overbooking prevention. Pharmacy documents used simulated storage. |
| 65 | Re-run Compose after the health probe change, which recreates db. Query `SELECT count(*) FROM public.users WHERE email='admin@example.invalid';` against the same bind-mounted database. | Pass. The synthetic admin marker remained present once after recreation. |
| 66 | `docker stop dawak-production-local-db-1`; request both health endpoints; `docker start dawak-production-local-db-1`. Then `docker exec dawak-production-local-web-1 sh -c 'kill -TERM 1'`; check `docker inspect --format '{{.RestartCount}} {{.State.Status}}' dawak-production-local-web-1`. | Pass. DB stopped manually: liveness 200, readiness 503. DB manually started: readiness 200. Gunicorn process-level termination: Docker restarted the web container, counter 0 → 1, readiness 200. The database restart was operator recovery. The earlier Step 59-era lab attempt with counter 0 supplied no proof of automatic restart. |
| 67 | `docker stats --no-stream`; `docker image inspect dawak-web:v1 dawak-web:production-local --format '{{.Size}}'`; `git diff --check`. | Pass. Idle snapshot: DB 31.62 MiB/0.00%, web 108.1 MiB/0.03%, Nginx 19.89 MiB/0.00%. Docker reports 204,589,958 bytes for the existing v1 tag and 269,178,980 for production-local, about 64.6 MB higher. The tags contain different dependency sets, so the difference cannot be attributed to Gunicorn alone. This is a local idle sample, with EC2 sizing pending. |

## Troubleshooting

- A healthy PostgreSQL container can coexist with invalid web credentials. Use a positive and a negative password check from a different container and keep the operator credential out of the web service.
- If Nginx cannot start, confirm web readiness and the certificate mounts, then run `docker compose @compose exec -T nginx nginx -t`. The base config uses the official Nginx entrypoint to substitute only `DAWAK_PUBLIC_HOST`; Nginx runtime variables stay intact.
- Nginx 1.31.10 uses a shared upstream zone and Docker DNS at `127.0.0.11`. It refreshes the web address without a reload. A brief request failure is possible during recreation when there is only one web container. An unhealthy container does not restart solely because its health check fails. Docker's restart policy responds to process exit, and Compose uses the health status for startup ordering.
- The three-service stack is left running for review. Stop only this named project if desired, with `docker compose @compose stop`. Preserve the bind mount and local evidence.
- See the [learning handover](production-learning-handover.md), [EC2 runbook](ec2-deployment-runbook.md) and [CSE363 coverage](cse363-coverage.md).

The follow-up [Steps 68–74 terminal evidence](evidence/marc/production-local/68-74-terminal.txt) records the clean project, image IDs, security checks, DNS recovery, mocked AWS checks, and repeat suite results.
