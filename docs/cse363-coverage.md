# CSE363 requirements and acceptance matrix

The authoritative core handout is the nine-page AIU CSE363 Cloud Computing Project brief. Its six lead areas are covered by five students under instructor approval confirmed by the team. See the [contribution record](submission/contributions.md) and [evidence register](submission/evidence-index.md) for dated environments, expected and observed outcomes, and original screenshot references.

| Scope | Assessment | Main open item |
| --- | --- | --- |
| R1 EC2, R3 IAM, R5 S3, R6 Docker, R7 CLI | Pass in recorded evidence | Package the selected AWS artifacts with the report. |
| R2 VPC | Pass | E21 confirms the two inbound rules. E22 confirms the private subnet route table is local-only. |
| R4 EBS | Pass | E24–E28 verify stop/start, the same EBS filesystem and matching database counts and checksums, followed by external readiness. E16/E02 document separate snapshot completion and restoration. |
| R8 operations and cost | Partial | Estimate supplied. Actual billing and final retained-resource inventory are unavailable. |
| T1–T8 | Pass on the individual acceptance objectives listed in the evidence register | Retain the environment and scope of each test. T3 covers container recreation and the separate EC2 stop/start persistence check. |
| MCP deployment, agent, portability | Recorded at the time of the AWS demonstrations | Public service status is time-sensitive. |
| MCP security | Pass | E23 records deployed tokenless HTTP 401 over verified TLS. Local tests separately cover invalid bearer, scope and ownership. |
| MCP delivery package | Partial | E29 proves successful DNS-01 simulation and hook invocation. Actual production renewal and individual hook exit status were outside that verification. Final three-client video remains to be assembled. |

[Core report](submission/reports/dawak-core.pdf) · [Bonus report](submission/reports/dawak-mcp.pdf) · [Demo and submission checklist](submission/demo-and-submission.md)
