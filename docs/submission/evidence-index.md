# Evidence and requirements register

Baseline `e8886b9656c06a748968a211b247822a7f0ac26c`. Audit dates identify historical evidence only. AWS means recorded cloud evidence. Local means Docker, PostgreSQL or mocked checks. Dates without a reliable timestamp are marked unestablished. Pass means an observed result meets the listed objective. Partial means some results or supporting artifacts are missing. Pending means the required direct artifact is still outstanding.

## Core requirements and acceptance

| ID | Expected result and method | Observed result | Environment and date | Status and evidence |
| --- | --- | --- | --- | --- |
| R1, T1 | Reach EC2 over HTTPS and complete a meaningful workflow | Recorded app search and reservations, with healthy deployed services | AWS, 17–18 Dec 2026 | Pass. [E04 deployed search](evidence/E04-demo-search.png), [E12 rollout](evidence/E12-mcp-health-rollout.png), archive steps 44–47 and 126–130. |
| R2, T6 | Confirm effective routing and external boundary | Private 10.0.2.0/24 routes only to 10.0.0.0/16 locally. Inbound TCP 443 is public and TCP 22 is restricted to one /32. Prior external tests show 443 reachable and TCP 80, 5000, 5432 and 8000 blocked. | AWS, 18 Dec 2026 | Pass. [E21 inbound rules](evidence/E21-security-group-inbound.png), [E22 private routes](evidence/E22-private-subnet-effective-routes.png), [E01 port test](evidence/E01-edge-port-test.png). |
| R3, T6 | Use the instance profile and demonstrate allow/deny | LabInstanceProfile and IMDSv2 recorded. S3 access worked and an IAM operation returned AccessDenied. | AWS, 17 Dec 2026 sequence | Pass. [E10 CLI assertions](evidence/E10-cli-assertions.png), [E20 instance-role and denied action](evidence/E20-instance-role-and-iam-denial.png), archive 140a. |
| R4, T3 | Persist records across container recreation and EC2 stop/start | The EBS UUID, counts and checksums, and completed reservation 1 matched across the EC2 cycle. Existing services recovered and public readiness returned 200. Container recreation was verified separately. | AWS, 17–18 Dec 2026 | Pass. [E03 container persistence](evidence/E03-persistence-stock.png), [E24–E28 stop/start](#18-december-aws-verification). |
| R4, T5 | Restore a snapshot to a new volume and query a sample record | Snapshot completion, restored volume, isolated PostgreSQL, and matching sample inventory and reservation were recorded. | AWS, 17 Dec 2026 sequence | Pass. [E16 snapshot completion](evidence/E16-snapshot-completed.png), [E02 restored record](evidence/E02-restored-reservation.png), archive 133a–136b. |
| R5, T4 | Private S3, retained object versions and authorized retrieval | Previous version content retrieved. Versioning and all four public-access block assertions passed. Application upload and authorized workflow recorded separately. | AWS, 17 Dec 2026 sequence | Pass. [E17 prior-version command and result](evidence/E17-s3-version-command-and-result.png), [E10 CLI assertions](evidence/E10-cli-assertions.png), archive 126d and 139A–C. |
| R6, T2 | Build a custom image and show cooperating services, health, logs and isolation | Multi-stage non-root execution, Compose communication and local fresh install measured. AWS rollout shows healthy web, MCP and persistent database. | Local and AWS, 17–18 Dec 2026 | Pass. [E12 rollout](evidence/E12-mcp-health-rollout.png), [local steps 68–74](../evidence/marc/production-local/68-74-terminal.txt). |
| R7, T7 | Run three CLI operations across two services and a reusable command | Assertions verify EC2, EBS and S3. Prior-version retrieval and IAM denial also recorded. CLI is scriptable and repeatable but requires known inputs and permission context. | AWS, 17 Dec 2026 sequence | Pass. [E10 assertions](evidence/E10-cli-assertions.png), [AWS script](../../scripts/verify-aws-deployment.sh). |
| R8, T8 | Monitor, diagnose and recover from a realistic service failure. Explain cost and cleanup. | AWS archive 142b/148 records restart recovery and monitoring. Local Step 66 distinguishes an operator-started DB from automatic web process recovery. Restore cleanup recorded in archive 137. Cost is illustrative. | AWS and local, 17–18 Dec 2026 | T8 pass, R8 partial. [E18 automatic AWS restart](evidence/E18-automatic-web-restart.png) shows RestartCount 0 → 1 and readiness after terminating PID 1. [Local evidence](../production-local.md#evidence-index-and-results), [cost](../ec2-deployment-runbook.md#6-acceptance-monitoring-and-cleanup). Actual billed cost and complete final cleanup inventory unavailable. |

## MCP bonus

| ID | Expected and observed results | Environment and date | Status and evidence |
| --- | --- | --- | --- |
| B1 | Remote HTTPS on 443, Streamable HTTP, four typed tools. Live deployment and client tool execution recorded. Sidecar port 8000 externally blocked. | AWS, 18 Dec 2026 rollout sequence | Pass. [E12 rollout](evidence/E12-mcp-health-rollout.png), [E01 ports](evidence/E01-edge-port-test.png), [tool contract](../mcp-agent.md). |
| B2 | Runtime discovery and real multi-step agent work. Gemini selected search and availability. A separate signed confirmation preceded the write. | Local, 17 Dec 2026. AWS, 18 Dec 2026. | Pass. [E13 local approval](evidence/E13-local-app-confirmation.png), [E05 AWS agent output](evidence/E05-app-gemini-read.png), [E19 AWS approval](evidence/E19-aws-app-confirmation.png), [E06 AWS row 38](evidence/E06-aws-pending-reservation.png). Local row 8 is separately documented under Steps 159B–F. |
| B3 | Enforce bearer authentication and patient scope | Production tokenless request returned 401, a Bearer challenge and JSON denial over verified TLS. Local tests cover invalid bearer, scope, ownership, locked accounts and idempotency. | Local and AWS, 18 Dec 2026 deployed check | Pass. [E23 deployed denial](evidence/E23-deployed-tokenless-401.png), [local tests](../../tests/test_mcp_agent.py). |
| B4 | Use the same server from the app, Claude and Codex. All three clients have recorded successful activity. | AWS, 18 Dec 2026 sequence | Pass. [E05 app](evidence/E05-app-gemini-read.png), [E07 discovery](evidence/E07-claude-discovery.png), [E08 Claude](evidence/E08-claude-live-read.png), [E09 Codex](evidence/E09-codex-live-read.png). |
| B5 | Submit source, architecture, setup and demo video. Code, configuration, diagrams and scripts are present. | Repository and submission package | Partial. [Diagram](diagrams/ai-mcp.svg), [bonus report](reports/dawak-mcp.pdf), [recording script](demo-and-submission.md#mcp-bonus-video). Finished video pending. |
| B6 | Core continues independently of bonus. Health, readiness and search served with MCP stopped and provider unavailable. | Local, prior pre-merge verification | Pass. [Local MCP results](../mcp-agent.md#local-results). |

## 18 December AWS verification

- [E21](evidence/E21-security-group-inbound.png) shows exactly two inbound rules: TCP 443 from 0.0.0.0/0 and TCP 22 from one /32. The SSH address is redacted. [E22](evidence/E22-private-subnet-effective-routes.png) shows the selected 10.0.2.0/24 private subnet and its only route, 10.0.0.0/16 local. There is no IGW or NAT default route.
- [E23](evidence/E23-deployed-tokenless-401.png) records the tokenless request to the deployed MCP endpoint at 17:27:21 UTC. HTTP 401 Unauthorized, WWW-Authenticate: Bearer, and JSON error Access denied were observed without bypassing TLS verification.
- [E24](evidence/E24-ec2-before-stop.png) records the baseline at 17:33:17 UTC. [E25](evidence/E25-ec2-stopped.png) shows Stopped and [E26](evidence/E26-ec2-started.png) shows Running with 3/3 checks. [E27](evidence/E27-ec2-after-start.png) records boot at 17:37:28 UTC and inspection at 17:41:07 UTC. The original screenshots show the same UUID at /mnt/ebs-data. The copies mask the UUID. Container creation ages and uptimes support recovery of the existing services, and the operator confirms no manual container restart. [E28](evidence/E28-external-readiness-after-start.png) records HTTPS 200 and JSON status ready at 17:42:34 UTC.

| Database check | Before and after |
| --- | --- |
| Reservations | 38, checksum `4f43a7f28e1da990afa987272cd16f10` |
| Inventory listings | 481, checksum `6bd9522af2541a94c9db8c9069962d03` |
| Reservation ID 1 | Quantity 3, completed |

[E29](evidence/E29-dns01-simulation-and-deploy-hooks.png) records the DNS-01 challenge, successful simulated renewal, invocation of both deploy hooks, and a later not-yet-due result. The archived certificate capture 168d shows the production domain certificate expiring 18 March 2027. Capture 169d shows the timer enabled and renewal service exit status 0. The log does not establish a production renewal, individual hook exit statuses, or an independently observed Nginx reload.

## Remaining gaps

- The finished three-client video is pending. E23 can be included in the final cut.
- Direct evidence of the specific invalid-bearer Claude attempt remains unavailable. The deployed tokenless rejection supplies the required negative case.
- Separate Nginx reload output and individual hook exit results were not established by the simulation.
- Actual lab charges and a complete final retained-resource inventory remain unavailable.

## Curated image provenance

The private original archive is `Desktop/Dawak/docs/evidence/marc/aws`. The published excerpts are fresh raster images cropped to result areas. The reconciliation checked both the AWS and Docker trees recursively (137 prior PNGs, one image-only PDF, two Markdown files, and 11 newer screenshots). The older Docker evidence shows local container recreation and manual operator recovery, so it does not close the EC2 lifecycle gap. Original screenshots are preserved. Captures of secret entry, signed URLs, environment variables and account configuration were excluded. Review the final video independently.

| Copy | Original basename | What the excerpt shows |
| --- | --- | --- |
| E01 | `169f-external-network-security.png.png` | External port results. |
| E02 | `136b-restored-reservation-inventory.png.png` | Restored reservation and inventory output. |
| E03 | `138-production-data-persistence.png.png` | Persisted row and physical/reserved counts. |
| E04 | `170A19-egypt-demo-search.png.png` | Fictional branches and synthetic data notice. |
| E05 | `170B5-live-gemini-mcp-search.png.png` | Genuine Gemini search and availability steps. |
| E06 | `170B8-ai-reservation-database.png.png` | AWS demonstration pending reservation. |
| E07 | `170C11-claude-tool-discovery.png.png` | Claude permissions and discovery. |
| E08 | `170d12-claude-live-tool-execution.png.png` | Completed Claude read. |
| E09 | `170Dd9-codex-live-mcp-execution.png.png` | Completed Codex read. |
| E10 | `147-aws-cli-verification.png.png` | Instance, storage and S3 assertions. |
| E11 | `118-database-schema-and-ebs-verification.png..png` | Runtime schema and EBS bind mount. |
| E12 | `170A11-reliability-rollout.png.png` | Public Flask readiness and private MCP health. |
| E13 | `159d-agent-reservation-approval.webp.png` | Local signed approval UI. |
| E14 | `139C — Retrieve the previous version.png` | Retrieved older synthetic object content. |
| E15 | `140b-iam-denied-access.png.png` | A denied IAM operation. |
| E16 | `133a-ebs-snapshot-completed.png.png` | Encrypted 10 GiB snapshot at 100%, with redacted snapshot identifier. |
| E17 | `139C — Retrieve the previous version.png` | Version selection and result content, with bucket and version metadata redacted. |
| E18 | `142b-web-automatic-recovery.png.png` | Before and after restart counter, controlled SIGTERM, readiness, and redacted IP. |
| E19 | `170c5-live-gemini-mcp-search.png.png` | AWS signed approval form before the recorded pending row. |
| E20 | `142b-web-automatic-recovery.png.png` | SDK instance-role provider, versioning and IAM AccessDenied. Account, bucket and instance identity redacted. |
| E21 | `aws-security-group-inbound.png.png` | Final HTTPS and restricted SSH inbound rules. |
| E22 | `aws-private-subnet-effective-route-table.png.png` | Selected subnet and effective local-only routes. |
| E23 | `aws-mcp-tokenless-401 (1).png` | Actual tokenless HTTP response, challenge and body. |
| E24 | `aws-ec2-persistence-before-stop (1).png` | Before-stop EBS and database baseline. |
| E25 | `aws-ec2-persistence-stopped.png.png` | Stopped instance. |
| E26 | `aws-ec2-persistence-started.png.png` | Running instance with 3/3 checks. |
| E27 | `aws-ec2-persistence-after-start.png.png` | New boot and matching EBS and database results. |
| E28 | `aws-ec2-persistence-after-start-readiness.png.png` | External HTTPS readiness after startup. |
| E29 | `aws-dns01-renewal-and-deploy-hooks.png.png` | Successful simulation and deploy-hook invocation. |

The second before-stop and second tokenless captures show local searches and are excluded. The second tokenless capture also contains a local fixture value. The original evidence is unchanged.

No probe was repeated for documentation. The latest recorded local full suite passed **91 automated tests and 3 restricted-role workflows**. Prior test counts identify earlier runs.
