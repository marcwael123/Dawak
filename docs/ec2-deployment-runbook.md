# Dawak EC2 deployment runbook

Prepared locally. Run cloud commands only after Marc and the lab authorize the operations. Use synthetic data. The local stack passed verification, while EC2, EBS, S3, IAM and public HTTPS remain pending. Values in shell examples are operator-supplied. Keep temporary AWS credentials and private keys out of logs and Git.

## 1. Verify the existing infrastructure

Use the Learner Lab shell and set `AWS_REGION=us-east-1`. Verify the intended account there. Confirm the reported Amazon Linux 2023 x86_64 `t3.small`, Standard CPU credits, us-east-1a, encrypted 16 GiB gp3 root, and status checks. Check the public subnet's route through the Internet Gateway and the private route table for absence of an IGW route. Verify the security groups against the public subnet traffic path and the authorized SSH source. The student design uses one public-subnet EC2 and an unrouted private subnet without a NAT gateway.

~~~bash
aws sts get-caller-identity
aws ec2 describe-instances --instance-ids "$INSTANCE_ID"
aws ec2 describe-instance-status --instance-ids "$INSTANCE_ID" --include-all-instances
aws ec2 describe-route-tables --filters "Name=vpc-id,Values=$VPC_ID"
aws ec2 describe-security-groups --group-ids "$GROUP_ID"
bash scripts/verify-aws-deployment.sh "$INSTANCE_ID" "$VOLUME_ID" "$S3_BUCKET_NAME" "$APPROVED_GIB"
~~~

Run the read-only script after configuring the volume and bucket. It fails on a CLI error or mismatch. It checks `t3.small`, Standard credits, the expected AZ (default `us-east-1a` in `us-east-1`), `LabInstanceProfile`, enabled IMDS with required v2 tokens and hop limit 2, attached encrypted `gp3` storage of the approved size, enabled S3 versioning, and all four public-access blocks. Set `DAWAK_EXPECTED_AZ` when the approved AZ differs. The size argument defaults to 10 GiB, which is still pending approval. Save sanitized output. In the security group allow 22 from the approved source CIDR, 80 for validation/redirect, and 443 for approved users or the teaching demonstration. Keep 5000 and 5432 absent. Coordinate any public access window before opening ingress. [EC2 security groups](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-security-groups.html)

## 2. Attach and mount encrypted EBS

The proposed data volume is **10 GiB**, pending approval. Set `APPROVED_GIB` only after approval. Retain the root volume and existing data volumes. Choose baseline gp3 performance and the instance's AZ.

~~~bash
aws ec2 create-volume --availability-zone us-east-1a --volume-type gp3 --size "$APPROVED_GIB" --encrypted
# Set VOLUME_ID to the ID returned above.
aws ec2 wait volume-available --volume-ids "$VOLUME_ID"
aws ec2 attach-volume --volume-id "$VOLUME_ID" --instance-id "$INSTANCE_ID" --device /dev/sdf
aws ec2 wait volume-in-use --volume-ids "$VOLUME_ID"
~~~

On EC2 compare `lsblk -o NAME,SERIAL,FSTYPE,UUID,MOUNTPOINTS` to the EBS ID. Nitro may give the disk a different device name. Check `sudo wipefs --no-act "$DEVICE"`. Only for the positively identified new blank volume, after separate authorization to format, run `sudo mkfs.xfs "$DEVICE"`. Preserve the filesystem on existing and restored volumes. Add the entry below using the verified UUID and the actual filesystem type. Back up `/etc/fstab` and validate it before mounting.

~~~text
UUID=<verified-ebs-filesystem-uuid> /mnt/ebs-data xfs defaults,nofail 0 2
~~~

~~~bash
sudo mkdir -p /mnt/ebs-data
sudo findmnt --verify --verbose
sudo mount /mnt/ebs-data
findmnt --mountpoint /mnt/ebs-data -o SOURCE,UUID,FSTYPE,TARGET
sudo install -d -m 0700 /mnt/ebs-data/pgdata
~~~

Compare the displayed UUID to the expected one before creating `pgdata` or enabling Docker. Verify PostgreSQL ownership against the exact running image after initialization. During migration preserve the previous owner, PostgreSQL major version and a verified pre-cutover backup. [AWS EBS mount and UUID guide](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-using-volumes.html)

Install the Docker drop-in at `/etc/systemd/system/docker.service.d/10-dawak-ebs.conf`. Keep the `mountpoint` path aligned with `command -v mountpoint`. Replace the expected UUID and check that both commands are installed on the target host.

~~~ini
[Unit]
RequiresMountsFor=/mnt/ebs-data

[Service]
ExecStartPre=/usr/bin/mountpoint -q /mnt/ebs-data
ExecStartPre=/bin/sh -ec 'test "$(findmnt --mountpoint /mnt/ebs-data -n -o UUID)" = "<verified-ebs-filesystem-uuid>"'
~~~

Run `sudo systemctl daemon-reload` and apply the daemon restart during an approved maintenance window because the gate affects all Docker workloads on the instance. Check `systemctl cat docker` and `systemctl is-active docker`. Compose's bind mount disallows implicit source creation. The systemd gate also protects against a pre-existing directory on the root filesystem.

## 3. Create private versioned S3 and verify IAM

After approval, use a unique bucket name and recheck the region. These example creation commands assume us-east-1. Keep Bucket Owner Enforced ownership and default SSE-S3 encryption, and verify them for the chosen bucket.

~~~bash
aws s3api create-bucket --bucket "$S3_BUCKET_NAME" --region us-east-1
aws s3api put-public-access-block --bucket "$S3_BUCKET_NAME" \
  --public-access-block-configuration 'BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true'
aws s3api put-bucket-versioning --bucket "$S3_BUCKET_NAME" --versioning-configuration Status=Enabled
aws s3api get-bucket-encryption --bucket "$S3_BUCKET_NAME"
aws s3api get-bucket-versioning --bucket "$S3_BUCKET_NAME"
~~~

| Principal | Permissions to verify |
| --- | --- |
| Marc's authorized temporary session | Approved EC2/EBS reads and lifecycle actions, S3 bucket setup and authorized verification/cleanup. Review effective lab access before attempting provisioning. |
| EC2 workload profile | Bucket-level `s3:GetBucketVersioning`. Prefix-scoped `s3:PutObject`, `s3:GetObjectVersion` and `s3:DeleteObjectVersion` on `pharmacy-verification/*`. The version-delete grant supports exact-version rollback after failed registration. |
| Anonymous caller and non-admin user | No direct object access. Flask checks the Admin role before providing a short-lived authorized URL for the exact stored version. |

AWS Academy may prohibit new roles and policies. Use the supplied profile and document the effective grants. From inside the deployed web container test STS via boto3 and record only that the returned principal is the expected lab role. A safe denial check is a request for a known prohibited read or a synthetic object outside the authorized prefix. Distinguish an actual AccessDenied from a missing resource or expired session. Avoid requesting credentials directly from metadata for evidence. Verify anonymous access separately. [IAM roles for EC2](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/iam-roles-for-amazon-ec2.html) · [S3 Block Public Access](https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html)

Use a separate synthetic key under `lab-version-check/` with the operator identity for two writes to the same key. The application itself uses immutable random keys and conditional creates. Record the two version IDs privately, retrieve the first explicitly, and compare its payload. Then verify the application path independently with a synthetic PDF.

~~~bash
aws s3api put-object --bucket "$S3_BUCKET_NAME" --key "$TEST_KEY" --body first.txt --query VersionId
aws s3api put-object --bucket "$S3_BUCKET_NAME" --key "$TEST_KEY" --body second.txt --query VersionId
aws s3api list-object-versions --bucket "$S3_BUCKET_NAME" --prefix "$TEST_KEY"
aws s3api get-object --bucket "$S3_BUCKET_NAME" --key "$TEST_KEY" --version-id "$FIRST_VERSION" retrieved.txt
cmp first.txt retrieved.txt
~~~

## 4. Deploy privately and enable HTTPS after approval

Transfer the approved Git revision using an authorized Git identity or an archive over SSH with the host key verified. Keep the Git token off the instance if transferring an archive. Verify the exact revision and review contents before transfer. Install Docker and Git using the approved AMI/bootstrap path. Verify the Linux amd64 Docker Compose plugin, `docker compose version`, and `docker compose config --quiet`. Local overrides using `!override` require Compose 2.24.4 or later. Use the official signed package source where available. [Docker Compose plugin installation](https://docs.docker.com/compose/install/linux/)

Use `umask 077` and place `.env` in the deployment directory with mode 0600. Set distinct operator/runtime PostgreSQL passwords and a stable high-entropy `SECRET_KEY`. Set `EBS_PGDATA_PATH=/mnt/ebs-data/pgdata`, the actual region and versioned bucket, a non-overlapping Docker subnet and static proxy IP, and `DAWAK_PUBLIC_HOST` to the current public IPv4. Keep `compose.local.yaml` and local TLS material out of the deployment. Use the [hardening runbook](deployment-hardening.md) to start only db, migrate/provision, set the runtime password and bootstrap the first admin before opening app traffic. Keep demo data synthetic. Existing databases require backup, supported PostgreSQL version, same database name and operator access.

Confirm approved public IP certificate issuance and ports before Certbot. If no domain is available, the approved Let’s Encrypt short-lived IP certificate is the public option. An SSH tunnel with a correctly trusted private certificate is a private fallback which may need instructor approval for the demonstration. Once authorized, bootstrap with standalone validation while port 80 is free:

~~~bash
sudo certbot certonly --standalone --preferred-profile shortlived --ip-address "$DAWAK_PUBLIC_HOST"
~~~

Place the certificate chain and key in the protected `/etc/dawak/tls` mount. Create `/var/www/acme`; start the stack and confirm the challenge path. Configure renewal with Certbot 5.4+ using webroot and test the renewal configuration in staging. Use a deploy hook to install the current chain and key with root ownership and private key mode 0600, then run `docker compose exec -T nginx nginx -t` and `docker compose exec -T nginx nginx -s reload` from the deployment directory. Verify the served expiration and schedule. Re-read the public IP after stop/start and reissue if it changes. Update `.env` and recreate web and Nginx when the address changes. [Certbot IP certificate and webroot guidance](https://letsencrypt.org/2026/03/11/shorter-certs-certbot/)

~~~bash
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
docker compose exec -T nginx nginx -t
curl --fail "https://$DAWAK_PUBLIC_HOST/ready"
~~~

Keep signed URLs, cookies and credentials out of logs and captures. Use targeted status output and a clean client for public TLS verification.

## 5. Persistence and backup drill

Create a synthetic application record. Verify it after PostgreSQL container recreation and after an approved EC2 stop/start. Verify the EBS UUID and health status each time. For a consistent snapshot quiesce application writes and cleanly stop PostgreSQL before requesting the snapshot, then resume services after the snapshot request has been accepted. Track snapshot completion separately.

~~~bash
aws ec2 create-snapshot --volume-id "$VOLUME_ID" --description 'Dawak approved synthetic recovery drill'
aws ec2 wait snapshot-completed --snapshot-ids "$SNAPSHOT_ID"
aws ec2 create-volume --availability-zone us-east-1a --snapshot-id "$SNAPSHOT_ID" --volume-type gp3
~~~

Set IDs from CLI output. Attach the new volume for the drill. Identify it by the new EBS ID, use a separate mount point and preserve the original database. The filesystem UUID may duplicate the original. For XFS, use the appropriate duplicate-UUID recovery mount options during inspection and avoid mounting by ambiguous UUID. Use a separate writable recovery copy and a different Compose project/network, with no published database port, to start the same PostgreSQL major version and read the synthetic marker. Record the mount, query and result. If AWS blocks restore, capture the error and obtain instructor approval for the substitute. [AWS snapshot consistency](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-create-snapshot.html) · [AWS restore procedure](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-restoring-volume.html)

## 6. Acceptance, monitoring and cleanup

Execute T1–T8 in the [coverage matrix](cse363-coverage.md). For T6 on authorized clients demonstrate one allowed path through HTTPS and two blocked paths such as TCP 5432 and 5000. Verify SSH from an authorized source and document the restricted-source rule. From the host verify both private service ports are unpublished. Record expected result, actual result, date and evidence. Measure `docker stats --no-stream` during realistic login and synthetic PDF upload activity. Review EC2 CPU, CPU credits, system status, host memory and disk space. Use Console metrics where permitted, and use `docker compose ps` and sanitized logs if CloudWatch graphs or alarms are restricted.

| Example estimate in us-east-1 | Monthly estimate or assumptions |
| --- | --- |
| t3.small Linux, 40 running hours | 40 × $0.0208 ≈ **$0.83**. Standard credits avoid Unlimited surplus-credit charges. Sustained load returns toward baseline when credits are depleted. |
| gp3 root 16 GiB and proposed data 10 GiB | 26 × $0.08 ≈ **$2.08** at baseline performance for a full month. The data volume size still needs approval. |
| Standard EBS snapshots, 4 GB-month stored | Example at $0.05 per GB-month ≈ **$0.20**. Stored changed blocks affect actual use. |
| S3 Standard, 1 GB-month including prior versions | Example at $0.023 ≈ **$0.02**, plus requests and egress. |
| Public IPv4, 40 billed hours | Example at $0.005/hour ≈ **$0.20**. Idle Elastic IPs and longer allocations can add charges. No NAT gateway budgeted. |

Illustrative total about **$3.34**, before transfer, requests, taxes or lab credits. Reprice in the AWS calculator against the actual account and duration. Track the Learner Lab balance during the session. [AWS Pricing Calculator](https://calculator.aws/) · [EBS pricing](https://aws.amazon.com/ebs/pricing/) · [S3 pricing](https://aws.amazon.com/s3/pricing/) · [VPC pricing](https://aws.amazon.com/vpc/pricing/) · [Standard CPU credits](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/burstable-performance-instances-standard-mode.html)

After the demo and retention approval, preserve the evidence and required backups. Stop the stack, stop the EC2 instance when idle, and remove only the approved temporary restore volume and synthetic S3 versions. Verify the exact snapshot and resource IDs before any destructive operations. Confirm approved cleanup of retained snapshots, volumes, unwanted object versions/delete markers and any idle IP separately because a stopped instance does not eliminate all charges. Record projected versus observed cost and the final resource inventory. No cleanup or live cloud operation was run for this local implementation.
