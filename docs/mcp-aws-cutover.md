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
