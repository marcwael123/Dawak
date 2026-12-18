# Dawak deployment hardening

Application hardening is complete. The production-deployment worktree has a verified [local Docker implementation](production-local.md). Public deployment remains pending EC2 changes, HTTPS approval and issuance, and live EBS, IAM and S3 verification. Follow the [EC2 deployment runbook](ec2-deployment-runbook.md) for the active configuration and cloud procedures.

The hardening review started from `origin/develop` at `9d0c913f00108d289dc2e1fa92a2b0fb53b5af36` and retained the existing six tables. The [Docker and Nginx patch](deployment-proposals.patch) preserves the original proposal. On the production-deployment branch, use the active Compose and Nginx files and the steps in the EC2 runbook.

## Application and database configuration

| Setting | Where it is needed |
|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD` | PostgreSQL initialization and operator procedures. Keep this credential out of the web container's normal environment. |
| `POSTGRES_DB` | PostgreSQL and web. Keep the current database name when migrating an existing installation. |
| `DB_APP_USER=dawak_app`, `DB_APP_PASSWORD` | Web only. Supply a distinct randomly generated password. The application uses these settings for request connections. |
| `SECRET_KEY` | Web. Supply a stable, random session-signing secret. |
| `DAWAK_TRUSTED_HOSTS` | Comma-separated list. Include the current public IPv4 and `127.0.0.1` for the container health check. |
| `DAWAK_PUBLIC_HOST`, `DAWAK_PROXY_IP`, `DAWAK_NETWORK_CIDR` | Proposed Compose deployment. Choose a Docker IPv4 subnet that does not overlap the VPC, existing Docker networks, or the host's other routes. Choose a static Nginx address inside that subnet. |
| `EBS_PGDATA_PATH=/mnt/ebs-data/pgdata` | Proposed Compose deployment. Create this directory only after verifying the correct EBS filesystem is mounted. |
| `AWS_REGION=us-east-1`, `S3_BUCKET_NAME`, `INVENTORY_FRESHNESS_HOURS=48` | Web and proposed Compose configuration. Supply the approved private bucket after provisioning. |

Keep real values in a protected, untracked environment file. The proposed Compose patch explicitly passes the settings each service needs and removes the blanket web `env_file`. Treat the existing `.env.example` as a baseline template and add the settings above to the deployment's local environment file.

`/health` checks HTTP liveness without connecting to PostgreSQL. `/ready` checks the six public tables and runtime read permissions with a bounded connection and statement timeout. It returns generic HTTP 503 during a database outage, missing schema, or invalid runtime configuration. It does not probe AWS. Startup requires the first schema transaction to finish before the database readiness query can pass.

### Fresh initialization

1. Apply the approved mount prerequisites below. Start only PostgreSQL with `docker compose up -d --wait db`. The existing initialization mount runs `database/schema.sql` only on an empty data directory.
2. Check that the proposed TCP health check has passed and all six tables are present. Apply the role and policy migration using the PostgreSQL operator. Run interactive `\password dawak_app` after provision, then configure the separate runtime password in the web environment. Do not load `database/seed.sql` on EC2.
3. Verify runtime readiness and bootstrap the first administrator before opening user traffic.

```sh
docker compose exec -T db sh -c 'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < database/provision-runtime.sql
docker compose exec db sh -c 'exec psql -X -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

In the interactive PostgreSQL terminal, enter `\password dawak_app`, provide the generated secret, then exit with `\q`. The role migration can run again on the same approved schema. It keeps existing records and passwords, rejects unexpected role ownership, attributes, memberships or users policies, and refreshes only the documented grants and policies.

### Existing database

1. Confirm the intended PostgreSQL major version and database mount. Take a verified backup of the current database and retain the existing operator account. Stop application writes for cutover. Move storage to EBS using the team's approved copy or restore procedure if needed.
2. Run the migration after verifying the six tables are present. If they are missing on an already initialized data directory, identify the correct database and mount first. Apply `database/schema.sql` manually only to an intentionally empty Dawak database.
3. Set the runtime password interactively, switch Flask to the dedicated role, and verify `/ready`, registration, and Admin, inventory and reservation flows. Retain the old image and backup for rollback. If an application rollback uses the old PostgreSQL role, keep service access restricted until the hardened cutover is restored.

The runtime role has workflow-specific table and column grants. A users policy permits patient and pharmacy signup through the runtime login. Admin account creation, deletions, DDL, and role administration require operator authority. The shared web role still performs authorized business operations, including pharmacy verification and medication approval. Flask's role and ownership checks protect those actions. The migration revokes public temporary-table privileges in the Dawak database. Assign any separately approved maintenance role explicit privileges if it needs temporary tables.

### First administrator

Run from a trusted operator shell while public access is disabled. The command prompts for the operator password and confirms the new application password without echo. Use an existing administrator for an already configured site.

```sh
docker compose run --rm --no-deps web flask --app app bootstrap-admin \
  --db-user YOUR_OPERATOR_ROLE --email YOUR_ADMIN_EMAIL \
  --full-name "Administrator Name" --phone "+201234567890"
```

The bootstrap command checks table-owner or equivalent authority and serializes the first insert. It refuses the runtime role, any existing administrator, and an email already registered to another account. The one-off container receives the operator password through the terminal prompt. The regular web service receives only runtime credentials.

## Proposed deployment changes for Marc

The patch replaces the image entry point with Gunicorn and uses `/ready` for web startup. Initial settings are 2 gthread workers and 2 threads per worker. Measure process and host memory, response latency, and CPU credits under realistic login and upload traffic before increasing them. Gunicorn accepts the canonical forwarded HTTPS header from the exact configured Nginx IPv4 address. Nginx overwrites that header and removes alternate forwarded headers. Flask validates the effective Host. Cookie and CSRF settings are preserved.

The Compose proposal keeps Flask and PostgreSQL unpublished, adds Nginx port 443, sets a static proxy address on the existing bridge, and uses a TCP query for all six PostgreSQL tables. The EBS bind uses long syntax with `create_host_path: false`. This prevents creating a missing data directory. The host mount gate below also protects against a leftover directory on root storage when the EBS mount is absent.

### Amazon Linux 2023 and mount order

1. Confirm the installed Docker Engine is healthy. Install the official Linux amd64 Docker Compose CLI plugin using the lab-approved package source or the [official Compose plugin installation method](https://docs.docker.com/compose/install/linux/). If installing the bundled binary manually, pin a reviewed release, verify its checksum, place it in a system-wide Docker CLI plugin directory, and verify `docker compose version`. Verify that the installed plugin accepts `up --wait` and the proposed bind syntax using `docker compose config --quiet`.
2. In the agreed maintenance window, identify the attached EBS filesystem and mount it by UUID at `/mnt/ebs-data`. Confirm the expected filesystem with `findmnt --mountpoint /mnt/ebs-data` before creating `pgdata`. Verify owner and permissions for the selected PostgreSQL image and any restored files. Use a private data directory. Preserve the existing filesystem and backup.
3. Before enabling the deployment's containers, apply a Docker systemd drop-in such as `/etc/systemd/system/docker.service.d/10-dawak-ebs.conf`:

```ini
[Unit]
RequiresMountsFor=/mnt/ebs-data

[Service]
ExecStartPre=/usr/bin/mountpoint -q /mnt/ebs-data
```

Verify the actual `mountpoint` binary path. Reload systemd and activate the change during the maintenance window. This gate applies to the entire Docker daemon, so automatic container recovery also waits for the EBS mount. If the EC2 host runs other Docker workloads, coordinate the fail-closed behavior before applying it. Test the expected EBS mount and application readiness after the approved stop/start drill.

### HTTPS, pending Learner Lab approval

Use a publicly trusted Let's Encrypt certificate for the current EC2 IPv4 if port 443 and ACME validation on port 80 are permitted. No domain or paid AWS service is needed. IP certificates last 160 hours. Recheck the IP after stop/start and update the certificate, fixed redirect host, and trusted-host configuration if it changes. A team-trusted local CA through SSH is a private fallback if public 443 is unavailable. A temporary tunnel is suitable only for an explicitly approved synthetic-data demonstration. Issuance and cloud network changes remain pending. [Let's Encrypt IP certificate and Certbot guidance](https://letsencrypt.org/2026/03/11/shorter-certs-certbot/)

After approval, verify Certbot 5.4 or newer and set `DAWAK_PUBLIC_HOST` to the current public IPv4. The active Compose configuration renders that value through the official Nginx template entrypoint. Before starting Nginx, when the validation port is free, Marc can issue a certificate with:

```sh
sudo certbot certonly --standalone --preferred-profile shortlived --ip-address "$DAWAK_PUBLIC_HOST"
```

Create `/var/www/acme` and copy only this site's certificate chain and private key into the root-owned `/etc/dawak/tls` directory. Keep the private key mode 0600. The proposed Nginx files read this dedicated directory. Configure Certbot renewal to use the Nginx webroot at `/var/www/acme` and execute a deploy hook that installs the refreshed chain and key, runs `docker compose exec -T nginx nginx -t`, and reloads Nginx after validation. Verify renewal in staging and test a real browser over HTTPS without disabling certificate verification.

## Isolated verification

Gunicorn 27.0.1 installed and ran on Linux amd64 with Python 3.12. In the rebuilt image, **77 tests passed with zero failures or skips**. This preserved all 70 previous tests and added seven hardening tests. The original suite uses the isolated operator fixture where it needs DDL or fixture cleanup. A separate run of all three final workflow tests under `dawak_app` passed, including document-backed pharmacy approval with simulated storage, authorized catalog management, inventory, reservation, and Search.

The test database role was denied permanent and temporary table creation, role creation, role switching, policy changes, record deletion, administrator insertion, user role editing, document reference editing, and reservation price updates. Tests exercised first-admin creation, password hashing, repeated-bootstrap refusal, and rejection of runtime credentials. The role migration succeeded on a fresh schema and again after seeding the isolated database.

The image served live Gunicorn requests for `/health`, `/ready`, and database-backed Search. A separate local proxy probe verified that the canonical HTTPS header is honored from the configured source and ignored from an untrusted source. Host validation returned a clean HTTP 400 for an untrusted Host. Readiness returned 503 for a database without the schema and for an unreachable PostgreSQL listener. The proposal patch passed `git apply --check`. Its Nginx, Compose, EBS and systemd settings, live S3, and EC2 sizing are pending Marc's implementation and cloud verification.

For repeatability, set `DAWAK_TEST_DATABASE=1` and `DAWAK_TEST_HARDENING=1` only against a disposable PostgreSQL instance. Initialize and seed `dawak`, create `dawak_bootstrap` with schema and grants but an empty users table, and leave `dawak_uninitialized` empty. Set `POSTGRES_USER` and `POSTGRES_PASSWORD` to the temporary test operator and `DAWAK_TEST_RUNTIME_PASSWORD` to the isolated runtime password. Run `python -m unittest discover -s tests -v` with `app/` on `PYTHONPATH`. The fixture-heavy baseline uses the operator via `DB_APP_USER` and `DB_APP_PASSWORD` in Flask testing mode. Repeat `test_final_workflows.py` with the dedicated runtime role and keep `DAWAK_TEST_DATABASE=1`.

### Private S3 and IAM verification

Confirm that the Learner Lab permits the planned bucket and instance profile configuration. Enable bucket versioning and Block Public Access. Use `LabInstanceProfile` through the standard SDK credential chain, with IMDSv2 required and the container-compatible hop limit. Keep static AWS keys out of the web container. Verify the role identity from that container without printing credentials. Confirm bucket-level versioning reads and prefix-limited `PutObject`, `GetObjectVersion`, and exact-version cleanup permissions. Document allow and deny results using synthetic objects. Verify an authorized Admin download of the exact stored version, deny unapproved access, and keep presigned URLs out of logs and evidence. [Boto3 credential chain](https://docs.aws.amazon.com/boto3/latest/guide/credentials.html) · [Version-specific S3 access](https://docs.aws.amazon.com/boto3/latest/reference/services/s3/client/get_object.html)
