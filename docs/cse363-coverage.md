# CSE363 requirements and acceptance matrix

Source: the official nine-page course handout **CSE363_Cloud_Computing_Project_Updated (1).pdf**, available in Marc's course folder. Requirements and tests below follow sections 5 and 8. The [local report](production-local.md) records the evidence from 17 December 2026 and the [EC2 runbook](ec2-deployment-runbook.md) gives procedures for pending cloud tests.

| Requirement | Current evidence | Remaining acceptance work |
| --- | --- | --- |
| R1 · EC2 | Marc reported that the Linux instance is running with 3/3 status checks. Deployment steps are prepared. | Verify the instance and bootstrap from the authorized lab, expose approved endpoint, execute T1. |
| R2 · VPC | Marc reported completing network setup. Local Compose bridge and service isolation verified. | Verify actual public/private route tables, IGW and security group. Record one allowed and two blocked paths. |
| R3 · IAM | Workload/operator permission matrix prepared. Local SQL runtime denials verified. | Verify `LabInstanceProfile`, IMDSv2 and live IAM allow/deny behavior. |
| R4 · EBS | Local bind-mount persistence demonstrated after PostgreSQL recreation. | Attach, mount, verify after EC2 stop/start and restore a snapshot to a fresh volume. |
| R5 · S3 | Local version-aware workflows passed with simulated storage. | Prove private bucket setup, prior version retrieval and protected document access. |
| R6 · Docker | Three services, multi-stage non-root web image, fresh runtime provisioning, TLS and DNS recovery verified. Versions, image IDs and idle measurements recorded. | Repeat Compose deployment on EC2 and attach clean-build results to final report. |
| R7 · CLI | Read-only acceptance assertions for EC2, CPU credits, EBS and S3 passed 22 local mock cases. | Execute at least three meaningful AWS CLI operations across two services and save sanitized results. |
| R8 · Operations and cost | Local outage, persistence and changed-IP recovery shown. The estimate uses Standard credits and 10 GiB proposed EBS data capacity, pending approval. | Capture cloud metrics, test backup/restore and approved cleanup, confirm estimates against lab usage. |

| Test | Expected evidence | Status |
| --- | --- | --- |
| T1 | Browser reaches EC2 and completes a meaningful workflow. | Pending EC2. Local HTTPS patient registration and login passed. |
| T2 | Cooperating services, status, logs and health. | Local pass, including clean-install Steps 68–69. Repeat during EC2 demonstration. |
| T3 | Data survives container recreation. | Local pass on the separate fresh database, Step 71. Repeat with EBS on EC2 and after instance stop/start when feasible. |
| T4 | Prior S3 version and controlled access. | Simulated pass for application integration, Step 64. Live proof pending. |
| T5 | EBS snapshot and restoration, or instructor-approved alternative. | Pending. |
| T6 | One allowed and two blocked network paths, plus IAM allow/deny where permitted. | Local bridge and publication checks passed, Steps 60–63. AWS boundary and IAM tests pending. |
| T7 | AWS CLI and reusable operation with verifiable results. | Script prepared. Cloud execution pending. |
| T8 | Diagnose and recover from stopped/unhealthy service. | Local pass, Steps 66 and 70–71. Fresh web recovery used Docker DNS and Nginx without restarting the proxy. Repeat on EC2. |

The final team package still needs the actual-resource architecture diagram, cloud verification evidence, the 5–10 page technical report, contribution log and AI-assistance declaration, and the live team demonstration. The official handout calls for six named lead areas. Confirm team-wide ownership and deliverables against the assignment.
