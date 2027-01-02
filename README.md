# Dawak

![Dawak logo](app/static/brand/dawak-logo.webp)

**Dawak** is an AI-powered, cloud-based healthcare platform designed to help patients locate and reserve imported and hard-to-find medications in Egypt.

The platform allows patients to search for medications, compare prices and availability across pharmacies, and submit reservation requests. Pharmacies can manage their inventory, update medication availability, and process reservations, while administrators oversee pharmacy verification and medication approvals.

Deployed on AWS using Docker, Dawak integrates cloud infrastructure, secure authentication, persistent storage, and role-based access control. It also features an intelligent AI assistant powered by Google Gemini and a Model Context Protocol (MCP) server, enabling integration with external AI assistants such as Claude and OpenAI Codex.

Dawak aims to improve medication accessibility, reduce the time patients spend searching for essential medicines, and bridge the gap between patients and pharmacies through a secure, scalable, and intelligent digital solution.

## Stack

Flask and Gunicorn, PostgreSQL 16, Nginx, Docker Compose, AWS EC2/EBS/S3, and the optional official MCP SDK and Gemini provider.

## Workflows

- Patients search by brand, active ingredient and area, compare eligible listings, and request or track reservations.
- Pharmacies submit verification documents, manage stock and prices, and confirm, reject or complete reservations. Pending requests hold no stock. Confirmation holds stock atomically, and collection reduces physical and held stock.
- Administrators review exact S3 document versions and manage pharmacy and medication approvals.
- The optional assistant uses Gemini and Dawak’s MCP tools to chain search and availability checks. A reservation requires a separate confirmation from the patient in the web app.

## Architecture and deployed evidence

Nginx terminates HTTPS on an EC2 instance in the public subnet. Flask runs on Gunicorn, PostgreSQL runs on the same host with an EBS-backed bind mount, and private versioned S3 stores verification PDFs. The EC2 instance profile supplies temporary credentials. Flask, PostgreSQL and the optional MCP sidecar have unpublished ports. The private subnet (10.0.2.0/24) is reserved for an internal tier. Its effective route table has only the VPC-local route. The recorded security group allows public TCP 443 and TCP 22 from one approved /32.

Recorded AWS deployment and client demonstrations used [Dawak over HTTPS](https://dawak-aiu.duckdns.org). Learner Lab sessions can end. The current endpoint state was not checked during packaging. The frozen implementation baseline is `e8886b9656c06a748968a211b247822a7f0ac26c`.

| View | Diagram |
| --- | --- |
| Core AWS | [Editable SVG](docs/submission/diagrams/core-aws.svg) · [PNG](docs/submission/diagrams/core-aws.png) |
| Optional AI and MCP | [Editable SVG](docs/submission/diagrams/ai-mcp.svg) · [PNG](docs/submission/diagrams/ai-mcp.png) |

The [18 December 2026 AWS evidence](docs/submission/evidence-index.md#18-december-aws-verification) records a successful EC2 stop/start persistence check, tokenless MCP rejection over verified TLS, and successful DNS-01 simulated renewal with both deploy hooks invoked.

## Start locally

1. Install Git, Docker with Compose 2.24.4 or newer for the documented override, and a trusted development certificate for HTTPS. Use a separate Compose project, loopback ports, subnet and disposable data directory.
2. Copy [the environment template](.env.example) to your ignored local environment file. Generate a Flask session secret and distinct PostgreSQL operator and runtime passwords. Use synthetic values and keep keys, passwords and certificates private.
3. Follow the [production-local quick start](docs/production-local.md) in order. Start PostgreSQL, wait for the final TCP listener, apply the runtime grants, and set the runtime role password before starting web and Nginx. The guide provides PowerShell and Bash commands.
4. Run the local health and readiness checks, then exercise search, login and reservations. Use the [Egyptian demo procedure](docs/egypt-demo-data.md) only against the intended synthetic database.

## Deploy and operate on AWS

Use the [EC2 runbook](docs/ec2-deployment-runbook.md) for the authorized Learner Lab environment. Verify the VPC, security group, IAM, EBS mount, private versioned S3, and Compose inputs before rollout. Use the [MCP cutover and rollback runbook](docs/mcp-aws-cutover.md) for the optional service, the live Dockerfile hotfix preservation, TLS and deployment controls, backup, and restore. Demo seeding requires separate explicit operator approval.

For faults, check public Flask liveness and database readiness separately, then inspect Compose health and sanitized logs. Never start PostgreSQL against a missing EBS mount. Keep backup and restore rehearsals isolated, verify retained records before changing traffic, and use the authorized teardown procedure to account for retained volumes, snapshots, S3 versions and IPv4 allocations.

The illustrative monthly cost is **$6.735** in us-east-1, with 40 EC2 runtime hours and 720 billed IPv4 allocation hours. The [cost assumptions](docs/ec2-deployment-runbook.md#6-acceptance-monitoring-and-cleanup) explain storage and exclusions. No actual billing total is claimed.

## Security and verification

Dawak uses role and ownership checks, CSRF protection, Secure/HttpOnly/SameSite session cookies, restricted database privileges, and version-specific S3 access. Inventory older than 48 hours is omitted from eligible search. The website and inventory workflows operate independently of MCP and Gemini.

The latest recorded local regression passed **91 automated tests and 3 restricted-role workflows**. Reproduce it against an isolated image using [the local PowerShell harness](scripts/test-production-local.ps1). The [evidence index](docs/submission/evidence-index.md) separates recorded AWS results, local tests, and outstanding artifacts.

For optional setup and troubleshooting, see [Gemini and MCP](docs/mcp-agent.md). The deployed MCP path in the recorded demonstration was `https://dawak-aiu.duckdns.org/mcp`. Issue separate read-only demo tokens privately. Use the guide’s Claude setup and Codex environment-variable configuration. Never include tokens in screen recordings.

## Known limitations

Dawak runs on one EC2 instance. Inventory is entered manually and becomes ineligible after 48 hours without verification. The lab limits IAM changes and public availability. MCP bearer tokens expire and have no individual revocation list. Tool responses carry numeric prices without an explicit currency field. The [MCP verification and demo guide](docs/mcp-agent.md#grading-and-demo) describes the optional demonstration.

## Team and submission

The instructor approved the five-member team, as confirmed by the team. The [contribution record](docs/submission/contributions.md) maps the six lead areas, original assignments, integration work, and AI assistance.

| Deliverable | Link |
| --- | --- |
| Core technical report | [PDF](docs/submission/reports/dawak-core.pdf) · [Editable DOCX](docs/submission/reports/dawak-core.docx) |
| MCP bonus report | [PDF](docs/submission/reports/dawak-mcp.pdf) · [Editable DOCX](docs/submission/reports/dawak-mcp.docx) |
| Requirements and evidence | [Evidence index](docs/submission/evidence-index.md) · [Coverage matrix](docs/cse363-coverage.md) |
| Demonstration and handoff | [Core acceptance evidence](docs/submission/evidence-index.md#core-requirements-and-acceptance) · [Optional MCP demo guide](docs/mcp-agent.md#grading-and-demo) |
| Implementation reference | [Application foundation](docs/application-foundation.md) · [Database design](docs/database-design.md) · [Integration results](docs/final-application-integration.md) |
