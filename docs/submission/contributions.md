# Contributions and AI assistance

The CSE363 handout defines six lead areas. The team confirms that its instructor approved a five-member team. The following maps lead accountability for the submission using documented assignments and repository history. Shared accountability does not attribute all implementation in an area to its lead.

| Member | Lead area and documented scope |
| --- | --- |
| Marc Wael | Docker and deployment. Also covers Testing and documentation through integration, test coordination, recovery evidence and handover. Implemented the reservations feature and led shared application integration. |
| Philopater Helmy | Identity and storage, EBS workstream. Implemented pharmacy inventory and its stock safeguards. Assigned EBS mounts, persistence, snapshots and recovery evidence. |
| John George | Identity and storage, IAM workstream. Implemented authentication, registration and verification intake. Documented IAM and took the permission-verification assignment. |
| Nadim Sherif | AWS compute and networking, with Marc on EC2 delivery. Also covers Automation and cost through the original network, regional cost and cleanup assignment, with Marc on CLI and operational evidence. Implemented medication search. |
| Abdelrahman Ahmed | Identity and storage, S3 workstream. Originally assigned Admin and S3 and designated for live S3 verification with John. The integrated Admin and S3 application work was completed by Marc with Codex assistance. |
| Cross-team, coordinated by Marc | Solution architect and researcher. Application foundation, integration review and comparison of storage, build and network alternatives are shared work. Marc coordinates the final architecture and report. |

Marc confirmed that S3 implementation and verification were shared team contributions. The dated record preserves the original assignments and identifies implementation work where the repository supports individual attribution. Cloud evidence establishes the team result.

## Dated contribution record

Dates below are Git author dates or dates of identified project records. An assigned workstream does not establish who executed an AWS command.

| Member | Date and actual implementation or verified record |
| --- | --- |
| Marc Wael | 13 Dec 2026: reservations and modular image, `cbfe72e`, `eea8fec`. 16 Dec: integrated the application and completed unfinished Admin/S3 application work with Codex, `f777dc6`. 17 Dec: production deployment implementation and local operational evidence, `4c29942`. 18 Dec: MCP reliability and demo deployment safeguards, `38966e3`. Marc's archive contains cloud operational captures and the team reports his manual Gemini browser demonstration. Individual command ownership should be confirmed against operator notes. |
| Philopater Helmy | 16 Dec 2026: implemented pharmacy inventory management, `b6c91f7`. Original EBS assignment is recorded in the integrated handoff. Cloud evidence shows attachment, snapshot and restoration. The reviewed captures do not establish that Philopater personally ran those commands. |
| John George | 15 Dec 2026: patient and pharmacy authentication, `53e7e67`. 16 Dec: versioned document submission and security corrections, `9a0cc47`, `faec1f7`. IAM ownership and S3 collaboration were assigned. The allowable and denied IAM actions are recorded under E10/E15. Individual live execution attribution remains for team confirmation. |
| Nadim Sherif | 15 Dec 2026: medication search and the module handoff, `77cb829`, `11ce996`. The integrated handoff identifies the original VPC, regional cost and cleanup assignment. Network captures identify resources and results without establishing personal execution. |
| Abdelrahman Ahmed | 16 Dec 2026 integration record: originally assigned Admin/S3 and designated for live S3 verification with John. The implemented Admin and S3 application integration is attributed to Marc with Codex assistance. Recorded AWS S3 operations support the team outcome. The reviewed evidence does not identify which individual executed particular AWS S3 operations. |

[App integration attribution](../final-application-integration.md#contribution-record) · [Cloud evidence register](evidence-index.md)

## AI-assistance declaration

Codex assisted with implementation and integration, regression tests, documentation, and the submission package. Existing individual commits are retained. Marc performed or reported manual operations and genuine Gemini browser testing. The evidence index identifies historical AWS captures, local automated checks, and pending artifacts. The team is responsible for reviewing and defending the code, cloud configuration, research and claims submitted under its name. Gemini is separately used at runtime as the optional agent’s model. Keep prompts and model inputs synthetic during demonstrations.
