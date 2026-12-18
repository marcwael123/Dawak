# MCP production cutover and rollback

This is an operator runbook for a future approved release. Nothing in it was executed on AWS. Use the existing Dawak EC2 instance, Elastic IP `23.23.97.161`, Compose project, EBS-backed PostgreSQL and S3 bucket. Never run the seed on this host.

## Preflight and backup

1. Confirm the current production app and certificate renewal are healthy. Verify the EC2 security group permits public TCP 443 and restricted SSH. Leave current HTTP-01 access unchanged during the transition. Confirm `findmnt --mountpoint /mnt/ebs-data` shows the intended filesystem and that Docker still uses the mount gate from the [EC2 runbook](ec2-deployment-runbook.md). Record the current Compose project, live image, release directory and TLS paths from the host. The commands below assume standard service names and a Compose-managed host.
2. In a trusted shell set `LIVE` to the existing release directory, `NEXT` to a separately prepared checkout of the approved MCP revision, `PROJECT` to the actual existing Compose project name and `DOMAIN` to the approved hostname. Preserve host-local deployment changes, including any Compose overlays, and translate the examples to include those overlays in their original order. If the live project configuration or mount differs from these assumptions, compare and resolve it before cutover.
3. Prepare a separate `$NEXT/.env` with mode 0600. Carry forward the actual database names, operator/runtime credentials, session secret and S3 settings. Require an absolute unchanged `EBS_PGDATA_PATH=/mnt/ebs-data/pgdata`. Set `DAWAK_PUBLIC_HOST=$DOMAIN`, `MCP_PUBLIC_ORIGIN=https://$DOMAIN`, and an independently generated `MCP_SIGNING_KEY`. Leave Gemini disabled for initial production cutover unless the teaching team has approved the account and data policy. Use synthetic data for any hosted inference.

~~~bash
set -euo pipefail
: "${LIVE:?existing release}" "${NEXT:?approved MCP release}" "${PROJECT:?existing Compose project}" "${DOMAIN:?approved domain}"
umask 077
core() { docker compose --project-name "$PROJECT" --env-file "$LIVE/.env" -f "$LIVE/compose.yaml" "$@"; }
next() { docker compose --project-name "$PROJECT" --env-file "$NEXT/.env" -f "$NEXT/compose.yaml" -f "$NEXT/compose.mcp.yaml" -f "$NEXT/compose.domain.yaml" "$@"; }
core ps
DB_BEFORE=$(core ps -q db)
test -n "$DB_BEFORE"
findmnt --mountpoint /mnt/ebs-data
OLD_IMAGE=$(docker inspect --format '{{.Image}}' "$(core ps -q web)")
docker image tag "$OLD_IMAGE" dawak-web:mcp-rollback
mkdir -p "$HOME/dawak-private-backups"
BACKUP="$HOME/dawak-private-backups/pre-mcp-$(date -u +%Y%m%dT%H%M%SZ).dump"
core exec -T db sh -c 'exec pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$BACKUP"
test -s "$BACKUP"
core exec -T db pg_restore --list < "$BACKUP" >/dev/null
~~~

Keep the backup restricted and validate restoration in a separate database before deploying. Preserve the existing S3 bucket and object versions. Do not change EBS mounts, AWS credentials, or production database passwords during this cutover.

## Domain and renewal

Recorded AWS evidence on 18 December 2026 shows successful DNS-01 simulated renewal for `dawak-mcp-domain` and invocation of `dawak-mcp-domain.sh` and `dawak-tls.sh`. A later scheduler run reported that the certificate was not yet due. The dry-run does not establish actual production renewal, individual hook exit status or an independently observed Nginx reload. [Renewal log excerpt](submission/evidence/E29-dns01-simulation-and-deploy-hooks.png)

Create a DNS A record for `$DOMAIN` pointing directly to `23.23.97.161`. Verify it externally, and remove an incorrect AAAA record if one exists. Use an automated DNS-01 plugin appropriate for the approved DNS provider. The concrete example below is for a zone already managed in Cloudflare with the Certbot plugin installed. It uses a root-only zone-scoped token at `/root/.secrets/certbot/dawak-dns.ini`. If no approved automation provider is available, treat domain renewal as a deployment blocker. [Certbot DNS plugin](https://certbot-dns-cloudflare.readthedocs.io/en/stable/) · [ACME challenges](https://letsencrypt.org/docs/challenge-types/)

~~~bash
getent ahostsv4 "$DOMAIN"
sudo certbot plugins
sudo certbot certonly --non-interactive --agree-tos --email "$ACME_EMAIL" \
  --cert-name dawak-mcp-domain --dns-cloudflare \
  --dns-cloudflare-credentials /root/.secrets/certbot/dawak-dns.ini \
  --dns-cloudflare-propagation-seconds 60 -d "$DOMAIN"
sudo install -d -m 0700 /etc/dawak/mcp-domain-tls
sudo install -m 0644 /etc/letsencrypt/live/dawak-mcp-domain/fullchain.pem /etc/dawak/mcp-domain-tls/fullchain.pem
sudo install -m 0600 /etc/letsencrypt/live/dawak-mcp-domain/privkey.pem /etc/dawak/mcp-domain-tls/privkey.pem
~~~

Create `$NEXT/compose.domain.yaml` as a local-only file. Exclude it via Git’s per-checkout exclude configuration before creating it. Use this content:

~~~yaml
services:
  nginx:
    volumes:
      - /etc/dawak/mcp-domain-tls:/etc/dawak/tls:ro
~~~

The override replaces the mount at the same target and leaves the existing IP certificate files intact. Configure a **lineage-scoped** Certbot deploy hook to copy the renewed chain and key into `/etc/dawak/mcp-domain-tls` and validate/reload the running Nginx container. Keep the existing IP renewal scheduler and hooks intact during the transition. Substitute the actual project and use these commands in the root-owned hook:

~~~sh
#!/bin/sh
set -eu
[ "${RENEWED_LINEAGE:-}" = /etc/letsencrypt/live/dawak-mcp-domain ] || exit 0
install -m 0644 "$RENEWED_LINEAGE/fullchain.pem" /etc/dawak/mcp-domain-tls/fullchain.pem
install -m 0600 "$RENEWED_LINEAGE/privkey.pem" /etc/dawak/mcp-domain-tls/privkey.pem
container=$(docker ps -q --filter label=com.docker.compose.project=REPLACE_PROJECT --filter label=com.docker.compose.service=nginx)
test -n "$container"
docker exec "$container" nginx -t
docker exec "$container" nginx -s reload
~~~

After cutover run `sudo certbot renew --cert-name dawak-mcp-domain --dry-run --run-deploy-hooks` and confirm external HTTPS with normal certificate validation. Then decide with the operator how to retire or preserve the old IP endpoint. An IP certificate using HTTP-01 still requires public port 80 while that renewal remains in service. The bonus's 443-only ingress gate is complete only after the approved domain renewal succeeds and the legacy HTTP-01 dependency has been resolved. Restrict SSH as before. Do not open 5000, 5432 or 8000.

## Apply and validate

~~~bash
next config --quiet
test "$(next ps -q db)" = "$DB_BEFORE"
core exec -T db sh -c 'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$NEXT/database/provision-mcp.sql"
core exec -T db sh -c 'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$NEXT/database/normalize-pharmacy-areas.sql"
next build web mcp
next up -d --no-deps --wait web mcp nginx
test "$(next ps -q db)" = "$DB_BEFORE"
next exec -T nginx nginx -t
curl --fail "https://$DOMAIN/health"
curl --fail "https://$DOMAIN/ready"
test "$(curl -sS -o /dev/null -w '%{http_code}' "https://$DOMAIN/mcp")" = 401
test "$(curl -sS -o /dev/null -w '%{http_code}' "https://$DOMAIN/internal/mcp/identity")" = 404
~~~

Apply both SQL scripts as the approved database operator. The optional ledger migration sets bounded lock and statement timeouts and checks ownership. The repeatable area migration changes only the three documented legacy pharmacy labels. Confirm the database identity before applying either script. If a migration fails, stop and investigate before deploying. Verify core login/search, authorized S3 retrieval with the normal approved process, and authenticated `initialize` and `tools/list` from Claude and Codex with a dedicated read-only synthetic patient credential. Do not run the local write smoke test against an existing production database.

## Rollback

Use the same EC2 host and project. Leave both database schemas, EBS and S3 records in place. Keep the domain certificate material separately so rollback does not modify the old renewal config. If the old IP HTTP-01 route is needed again and 80 was closed after cutover, restore the approved security-group rule before checking its renewal.

~~~bash
next stop mcp
docker image tag dawak-web:mcp-rollback dawak-web:v1
core up -d --no-deps --no-build --force-recreate web nginx
test "$(core ps -q db)" = "$DB_BEFORE"
core exec -T nginx nginx -t
curl --fail https://23.23.97.161/ready
~~~

The rollback tag command assumes the old Compose web image is `dawak-web:v1`. If a host overlay uses a different tag, retag to that exact image instead. Keep the original Git checkout, environment file, TLS paths and deploy hook. Coordinate recovering the fixed public hostname if users were moved to the new domain. Preserve the optional ledger so any surviving reservation retry retains its original idempotency record.

## MCP sidecar reliability update

After release approval, use the existing project and the complete live Compose overlay order with the approved release paths. Record the original MCP image and existing DB container. The probe is internal to MCP and returns only liveness. HTTPS `/mcp` still requires authentication. The probe does not check Flask, PostgreSQL or Gemini. An unhealthy status alone does not cause Compose to restart a running container. [Docker Compose healthcheck reference](https://docs.docker.com/reference/compose-file/services/#healthcheck)

Preserve the reported uncommitted EC2 Dockerfile hotfix in the live checkout. Do not pull into, reset or overwrite that checkout. Use a separate checkout for the approved release. Review any differences and stop if the release omits an operationally necessary local change.

~~~bash
set -euo pipefail
umask 077
test "$(realpath "$LIVE")" != "$(realpath "$NEXT")"
HOTFIX_DIR=$(mktemp -d "$HOME/dawak-mcp-hotfix.XXXXXXXX")
git -C "$LIVE" status --short -- mcp/Dockerfile
git -C "$LIVE" diff --binary HEAD -- mcp/Dockerfile > "$HOTFIX_DIR/mcp-Dockerfile.patch"
install -m 0600 "$LIVE/mcp/Dockerfile" "$HOTFIX_DIR/Dockerfile.live"
if ! cmp -s "$HOTFIX_DIR/Dockerfile.live" "$NEXT/mcp/Dockerfile"; then
  diff -u "$HOTFIX_DIR/Dockerfile.live" "$NEXT/mcp/Dockerfile" || test "$?" -eq 1
fi
~~~

Proceed after the operator confirms all observed differences are expected. Capture both running images before building the approved web and sidecar. Updating the web image is required for the locked-account MCP check.

~~~bash
DB_BEFORE=$(next ps -q db)
MCP_BEFORE=$(next ps -q mcp)
WEB_BEFORE=$(next ps -q web)
test -n "$DB_BEFORE" && test -n "$MCP_BEFORE" && test -n "$WEB_BEFORE"
docker image tag "$(docker inspect --format '{{.Image}}' "$MCP_BEFORE")" dawak-mcp:pre-reliability
docker image tag "$(docker inspect --format '{{.Image}}' "$WEB_BEFORE")" dawak-web:pre-reliability
next config --quiet
next build web mcp
next up -d --no-deps --wait --wait-timeout 60 web mcp
test "$(next ps -q db)" = "$DB_BEFORE"
next exec -T mcp python -c 'from urllib.request import urlopen; assert urlopen("http://127.0.0.1:8000/health", timeout=2).status == 200'
test "$(curl -sS -o /dev/null -w '%{http_code}' "https://$DOMAIN/mcp")" = 401
test "$(curl -sS -o /dev/null -w '%{http_code}' "https://$DOMAIN/mcp/health")" = 404
curl --fail --silent --show-error "https://$DOMAIN/health" | grep -Eq '"service"[[:space:]]*:[[:space:]]*"dawak"'
~~~

If this update fails before seeding, restore the recorded web and MCP images with the original overlay configuration. Verify that Nginx still reaches the services and that authenticated MCP works with a dedicated read-only test credential. Once locked demo accounts exist, keep the updated Flask authorization in place. If a web rollback is necessary while those accounts remain, keep public MCP ingress and its sidecar disabled until the check is restored or the verified pre-seed database is active.

~~~bash
docker image tag dawak-mcp:pre-reliability dawak-mcp:local
docker image tag dawak-web:pre-reliability dawak-web:v1
docker compose --project-name "$PROJECT" --env-file "$LIVE/.env" -f "$LIVE/compose.yaml" -f "$LIVE/compose.mcp.yaml" -f "$LIVE/compose.domain.yaml" up -d --no-deps --no-build web mcp
~~~

## Proposed exception for a synthetic-only AWS database

**Pending explicit approval. The prohibition at the start of this runbook remains in force.** Complete the web and MCP reliability rollout above before enabling demo seeding. This proposal is limited to a named database that the operator has confirmed contains only synthetic records. Verify database ownership, the existing EBS mount, disk capacity, PostgreSQL image, applicable database-level settings and role grants, and that no real patient data or real verification documents will become part of a demo. Use the exact live Compose command and overlay order. Close ingress for the maintenance window and stop all database writers, including ad hoc clients, scheduled jobs and the API. Keep the database running. Abort on any unexpected output or unexplained existing data. Preserve all S3 references and objects.

### Backup and isolated restore rehearsal

The examples use Bash and the `next` function defined above with the existing project and live overlay order. Verify the database owner and name independently. Keep external ingress closed throughout verification, even if an Nginx container is running. Keep the backup and manifests in restricted storage. The scratch restore reuses the PostgreSQL image from the active container, uses separate disposable storage and has no network or AWS credentials. PostgreSQL dumps can contain executable objects. Restore only this trusted, operator-created archive. [PostgreSQL restore reference](https://www.postgresql.org/docs/16/app-pgrestore.html)

~~~bash
set -euo pipefail
umask 077
: "${NEXT:?approved release}" "${DEMO_DB:?verified synthetic-only database}" "${DB_OWNER:?verified database owner}"
test "$DEMO_DB" != postgres
next stop nginx mcp web
dbsql() { next exec -T db psql -XAtq -v ON_ERROR_STOP=1 -U "$DB_OWNER" -d "$DEMO_DB" "$@"; }
dbsql -c 'SELECT current_database(), current_user, pg_is_in_recovery();'
DB_ID=$(next ps -q db)
test -n "$DB_ID"
PG_IMAGE=$(docker inspect --format '{{.Image}}' "$DB_ID")
AUDIT=$(mktemp -d "$HOME/dawak-demo-audit.XXXXXXXX")
BACKUP="$AUDIT/before.dump"
next exec -T db pg_dump -Fc -U "$DB_OWNER" -d "$DEMO_DB" > "$BACKUP"
test -s "$BACKUP"
sha256sum "$BACKUP" > "$AUDIT/before.sha256"
dbsql -f - < "$NEXT/database/demo-record-manifest.sql" | LC_ALL=C sort > "$AUDIT/before.rows"
dbsql -c 'SHOW statement_timeout; SHOW lock_timeout;'
dbsql -c "SELECT datname, datacl FROM pg_database WHERE datname = current_database();" > "$AUDIT/db-acl.txt"
SCRATCH="dawak-demo-restore-$(date -u +%Y%m%d%H%M%S)"
docker run -d --name "$SCRATCH" --network none --tmpfs /var/lib/postgresql/data -e POSTGRES_HOST_AUTH_METHOD=trust -e "POSTGRES_USER=$DB_OWNER" -e POSTGRES_DB=restore_check "$PG_IMAGE"
for attempt in {1..30}; do
  if docker exec "$SCRATCH" pg_isready -h 127.0.0.1 -U "$DB_OWNER" -d restore_check; then break; fi
  sleep 1
done
docker exec "$SCRATCH" pg_isready -h 127.0.0.1 -U "$DB_OWNER" -d restore_check
scratchsql() { docker exec -i "$SCRATCH" psql -XAtq -v ON_ERROR_STOP=1 -U "$DB_OWNER" -d restore_check "$@"; }
scratchsql -c 'CREATE ROLE dawak_app NOLOGIN'
docker exec -i "$SCRATCH" pg_restore --exit-on-error --single-transaction -U "$DB_OWNER" -d restore_check < "$BACKUP"
scratchsql -f - < "$NEXT/database/demo-record-manifest.sql" | LC_ALL=C sort > "$AUDIT/restored.rows"
cmp "$AUDIT/before.rows" "$AUDIT/restored.rows"
scratchsql -f - < "$NEXT/database/verify-egypt-demo.sql"
scratchsql -v allow_egypt_demo=on -f - < "$NEXT/database/seed-egypt-demo.sql"
scratchsql -f - < "$NEXT/database/verify-egypt-demo.sql"
scratchsql -f - < "$NEXT/database/demo-record-manifest.sql" | LC_ALL=C sort > "$AUDIT/rehearsal.rows"
comm -23 "$AUDIT/before.rows" "$AUDIT/rehearsal.rows" > "$AUDIT/rehearsal-changed-existing.rows"
test ! -s "$AUDIT/rehearsal-changed-existing.rows"
scratchsql -v allow_egypt_demo=on -f - < "$NEXT/database/seed-egypt-demo.sql"
scratchsql -f - < "$NEXT/database/demo-record-manifest.sql" | LC_ALL=C sort > "$AUDIT/rehearsal-repeat.rows"
cmp "$AUDIT/rehearsal.rows" "$AUDIT/rehearsal-repeat.rows"
docker rm -f "$SCRATCH"
~~~

For a first seed, expect the initial audit to have no demo cohort and verification to return `10|26|36|26|12|120|480|36|0|0` after insertion. The columns are patients, pharmacy accounts, locked accounts, branches, areas, medication presentations, listings, reservations, demo document references and held-stock mismatches. Expect 36 new users, 26 pharmacies, 480 listings, 36 reservations, zero document references, and up to 120 new medication rows depending on exact matches. If a cohort already exists, stop and review it separately. The script preserves its data and passwords. Never assume existing local or fixture passwords are safe on public ingress.

### Insertion and verification

Keep writers stopped and ingress closed. Confirm the backup checksum and the maintenance-period baseline immediately before insertion. If any exact comparisons fail, keep ingress closed.

~~~bash
: "${DEMO_SEED_APPROVAL:?record the explicit operator approval for this database before seeding}"
sha256sum --check "$AUDIT/before.sha256"
dbsql -f - < "$NEXT/database/demo-record-manifest.sql" | LC_ALL=C sort > "$AUDIT/live-preflight.rows"
cmp "$AUDIT/before.rows" "$AUDIT/live-preflight.rows"
test "$(dbsql -f - < "$NEXT/database/verify-egypt-demo.sql")" = '0|0|0|0|0|0|0|0|0|0'
dbsql -v allow_egypt_demo=on -f - < "$NEXT/database/seed-egypt-demo.sql"
test "$(dbsql -f - < "$NEXT/database/verify-egypt-demo.sql")" = '10|26|36|26|12|120|480|36|0|0'
dbsql -f - < "$NEXT/database/demo-record-manifest.sql" | LC_ALL=C sort > "$AUDIT/live-after.rows"
comm -23 "$AUDIT/before.rows" "$AUDIT/live-after.rows" > "$AUDIT/live-changed-existing.rows"
test ! -s "$AUDIT/live-changed-existing.rows"
dbsql -v allow_egypt_demo=on -f - < "$NEXT/database/seed-egypt-demo.sql"
dbsql -f - < "$NEXT/database/demo-record-manifest.sql" | LC_ALL=C sort > "$AUDIT/live-repeat.rows"
cmp "$AUDIT/live-after.rows" "$AUDIT/live-repeat.rows"
test "$(next ps -q db)" = "$DB_ID"
next up -d --no-deps --wait web mcp nginx
if locked_probe=$(next exec -T web flask --app app issue-mcp-token patient-01@dawak-egypt-demo.invalid 2>&1); then
  unset locked_probe
  exit 1
fi
grep -Fq 'No matching eligible patient' <<< "$locked_probe"
unset locked_probe
~~~

Verify core liveness, readiness and read-only search through controlled ingress before reopening. Confirm that token issuance for a locked demo patient fails. Confirm demo labels appear and no credentials or S3 documents were added. New demo accounts remain locked. Review pre-existing synthetic accounts and public test access separately. If a later demonstration needs logins, approve only the individual accounts needed and provision a uniquely generated password for each through a private operator channel. For inventory refresh use the [explicit listing-ID dry run and apply procedure](egypt-demo-data.md#operator-controlled-seed-procedure). Never refresh legacy stock by area or medication.

### Rollback

A SQL error rolls back the seed transaction. Sequence counters can advance after a failed insert. If verification fails after commit while writers are stopped, keep ingress closed and restore to a new database. Keep the seeded database and its storage intact. Review database-level settings and grants separately before switching the app, because a restore into a new database does not inherit them automatically. [PostgreSQL restore reference](https://www.postgresql.org/docs/16/app-pgrestore.html#APP-PGRESTORE-OPTION-CREATE)

~~~bash
next stop nginx mcp web
sha256sum --check "$AUDIT/before.sha256"
ROLLBACK_DB="dawak_demo_rollback_$(date -u +%Y%m%d%H%M%S)"
next exec -T db createdb -U "$DB_OWNER" "$ROLLBACK_DB"
next exec -T db pg_restore --exit-on-error --single-transaction -U "$DB_OWNER" -d "$ROLLBACK_DB" < "$BACKUP"
next exec -T db psql -XAtq -v ON_ERROR_STOP=1 -U "$DB_OWNER" -d "$ROLLBACK_DB" -f - < "$NEXT/database/demo-record-manifest.sql" | LC_ALL=C sort > "$AUDIT/rollback.rows"
cmp "$AUDIT/before.rows" "$AUDIT/rollback.rows"
~~~

An operator must review and reproduce the approved database-level grants and settings, then point only the web service at the replacement with a private Compose override. Leave the PostgreSQL service, mount and S3 settings in place. Run read-only application verification under maintenance controls, then reopen only with approval. If traffic has already resumed, keep both databases and reconcile intervening writes before any switch. Never restore the pre-seed archive over the active database or delete seeded rows, reservations or S3 references as part of this procedure.

After checking database-level settings and grants, create the override in the private audit directory. The example preserves the Compose file order used by `next`. If this host has other live overlays, include them before the rollback override.

~~~bash
printf 'services:\n  web:\n    environment:\n      POSTGRES_DB: "%s"\n' "$ROLLBACK_DB" > "$AUDIT/rollback-web.yaml"
rollback() { docker compose --project-name "$PROJECT" --env-file "$NEXT/.env" -f "$NEXT/compose.yaml" -f "$NEXT/compose.mcp.yaml" -f "$NEXT/compose.domain.yaml" -f "$AUDIT/rollback-web.yaml" "$@"; }
rollback config --quiet
rollback up -d --no-deps --wait web mcp
test "$(rollback ps -q db)" = "$DB_ID"
rollback exec -T web python -c 'from urllib.request import urlopen; assert urlopen("http://127.0.0.1:5000/ready", timeout=3).status == 200'
rollback up -d --no-deps --wait nginx
~~~
