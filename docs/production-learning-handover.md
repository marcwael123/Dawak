# Dawak production deployment oral-defense notes

A browser connects to Nginx over TLS. Nginx redirects plain HTTP and forwards HTTPS requests over Docker's private bridge to Gunicorn on port 5000. Gunicorn runs the Flask application, which opens a scoped PostgreSQL connection for database-backed routes. PostgreSQL runs as its own container. In AWS the database files live on an EBS filesystem and pharmacy approval documents live in private versioned S3.

| Concept | Role in Dawak |
| --- | --- |
| Docker image and container | The image packages Python, dependencies and code. The container is the running instance. A rebuilt or recreated container uses the same bind-mounted database files. |
| Compose | Describes the three services, bridge, mount, environment and startup conditions. The project name scopes the local stack. The override replaces production mounts and ports with local values. |
| Flask and Gunicorn | Flask handles routes, business logic, sessions and CSRF. Gunicorn runs the WSGI application with two workers and two threads per worker as an initial setting. Measure before changing it. |
| Nginx and TLS | Nginx is the only published edge. It terminates TLS, sets security headers and overwrites client forwarding assertions. Local `curl --cacert` explicitly trusts the development certificate. For public deployment use an approved publicly trusted certificate and a renewal path. |
| Docker networking and VPC | Docker DNS resolves service names inside the host. The VPC controls AWS routing and the security group controls instance ingress. Flask and PostgreSQL have no published ports. Application trust is limited to Nginx's fixed address for the scheme header, plus a host allowlist. |
| PostgreSQL roles | The operator initializes and changes schema, grants and the initial administrator. `dawak_app` handles routine operations. SQL grants and row-level policy restrict how it can write. Flask still decides whether the signed-in user may approve pharmacies or manage listings. |
| Persistent storage | A container filesystem is tied to the container. A bind mount maps a known host directory. EBS provides a block device on EC2 that can hold the PostgreSQL filesystem and be snapshotted. S3 holds document objects and versions, with authorization and retrieval handled using object keys and version IDs. |
| AWS identity | An EC2 instance profile lets the SDK obtain temporary credentials through IMDSv2. Static keys stay out of Compose and the repository. AWS Academy permission limits still need a live authorized check. |

## Explain the commands

- `docker compose ... config --quiet` validates interpolation without showing resolved environment values. `up --build --wait` builds and converges declared services, then waits for the relevant health checks.
- `psql ... -h db` uses TCP. Running TCP against the loopback interface inside PostgreSQL can still match a trust rule. Test correct and incorrect passwords from the web side of the Docker network.
- `docker port` checks publication. `EXPOSE` communicates intended container ports without making them host listeners. `nginx -t` checks configuration syntax and files. A verified HTTPS request checks the actual running path.
- `/health` asks whether the application process can respond. `/ready` checks its restricted database connection and all six tables. During a DB outage, 200 and 503 respectively are correct.
- `docker stop` is an intentional stop. Terminating PID 1 from inside the isolated web container exercised Docker's restart policy. `RestartCount` and successful HTTPS establish the observed result. The database manual recovery used `docker start`.
- A failed health check changes the container's health status without automatically restarting its process. With `restart: unless-stopped`, Docker can restart a process that exits. In the separate recreation drill, Docker assigned web a different IP. Nginx's shared upstream zone and Docker DNS resolver found the new address without a reload. The 8.7-second observation included Compose recreation, one timed-out client request, and health polling. [Nginx upstream resolver](https://nginx.org/en/docs/http/ngx_http_upstream_module.html)
- A schema-ready database can still lack the runtime role or its password. Provision `dawak_app` and set its password before starting web. Then wait for the application probe, which connects using the restricted runtime login.
- On the reported `t3.small` Standard credit mode, depleted credits limit sustained CPU performance toward baseline. The proposed 10 GiB EBS data volume is a separate storage decision pending approval. The read-only AWS script checks both the credit mode and the approved volume size. [AWS Standard credit mode](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/burstable-performance-instances-standard-mode.html)
- `findmnt` verifies the EBS filesystem before starting Docker. A directory can exist on root storage while EBS is absent, so checking the directory alone is insufficient.
- `aws ec2 describe-instances`, `aws ec2 describe-volumes` and S3 read operations provide repeatable proof of configuration. CLI output is scriptable. The Console is often faster for a lab overview and either interface can be restricted by IAM.

## Defend three choices

| Decision | Alternatives and trade-off | Dawak choice |
| --- | --- | --- |
| Build and execution | A single-stage image is easier to read and may carry build artifacts into runtime. Multi-stage gives an explicit dependency boundary. Non-root execution limits the permissions of the service process. | Keep multi-stage and non-root. Existing earlier single-stage lab tag showed 218 MB and earlier multi-stage tag showed 205 MB at Docker's display precision. The current production image is 269.2 MB with an expanded dependency set. These are observed local tags. [Docker build practices](https://docs.docker.com/build/building/best-practices/) |
| Persistence | A host-only directory is suitable for a lab but tied to that disk. EBS supports database filesystem access and snapshots. S3 offers object versions and authorized object access. | EBS for database files and S3 for PDF documents. Local recreation proved bind-mount persistence. Cloud recovery and version retrieval are pending. [EBS volume setup](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-using-volumes.html) · [S3 Versioning](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Versioning.html) |
| Compute and network | A separate private database host adds isolation and operational overhead. A managed compute platform reduces host maintenance but depends on lab permissions and budget. | A single EC2 with three Compose services meets the assignment's core pattern. The private subnet provides a documented placement boundary. No NAT gateway is required. Host failure remains a single point of failure. [EC2 security groups](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-security-groups.html) |

Marc performed the initial Docker and local preparation. Codex assisted with the corrections, tests and documentation listed in the [local implementation report](production-local.md). The team should review the report, reproduce the relevant steps and include that assistance in the assignment's declaration.
