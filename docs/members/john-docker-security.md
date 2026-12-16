# Dawak Docker security verification

John George · CSE363 Cloud Computing · feature/john

Local image `dawak-web:v1` · Docker Desktop Linux containers

## Result

The image ran test commands as UID 1000. The process could create temporary files in /tmp and could not create files in /root or directly in /app. The application source file /app/app.py remains writable by the runtime user. Both required secrets reached a temporary container as nonempty values.

These results come from manual tests reported by John. The checks used disposable containers with the default startup command overridden. They did not start Flask or PostgreSQL.

## Evidence and reproduction

Run from the repository root in PowerShell. The build completed 14 of 14 steps in 26.3 seconds.

```powershell
docker build -t dawak-web:v1 ./app
docker run --rm dawak-web:v1 whoami
docker run --rm dawak-web:v1 id
docker run --rm dawak-web:v1 touch /root/test.txt
docker run --rm dawak-web:v1 touch /app/test.txt
docker run --rm dawak-web:v1 ls -ld /app /app/app.py /tmp
docker run --rm dawak-web:v1 sh -c "touch /tmp/test.txt && ls -l /tmp/test.txt"
```

| Check | Observed result |
|---|---|
| Identity | appuser, UID 1000, GID 1000, only group 1000 |
| /root/test.txt | Permission denied |
| /app/test.txt | Permission denied. Directory owned by root, mode 0755 |
| /app/app.py | Owned by appuser, mode 0755 |
| /tmp/test.txt | Created by appuser, mode 0644. Parent directory mode 1777 |

The directory controls creation of new entries. The existing file's permissions control writing its contents. Consider keeping source files root-owned and limiting writes to designated directories. Retest application startup and file permissions after any change.

## Configuration and secrets

The Docker build context is ./app. Its .dockerignore excludes environment files, PEM files, keys and logs. The repository .gitignore excludes local environment files and allows .env.example. Compose passes .env to the web service and maps three PostgreSQL settings to the database service.

```powershell
docker run --rm dawak-web:v1 find /app -name ".env*" -o -name "*.pem" -o -name "*.key" -o -name "*.log"
git ls-files -- ".env" "*.pem" "*.key" "credentials" ".aws/*" "*.dump" "*.backup"
```

Both commands returned no matches. These checks cover only the listed paths and patterns. They do not inspect file contents, earlier image layers or Git history.

John created a local .env from .env.example and configured separate random values for SECRET_KEY and POSTGRES_PASSWORD. The following check displayed only whether each value was present and nonempty.

```powershell
docker run --rm --env-file .env dawak-web:v1 python -c "import os; print('SECRET_KEY configured:', bool(os.getenv('SECRET_KEY'))); print('POSTGRES_PASSWORD configured:', bool(os.getenv('POSTGRES_PASSWORD')))"
```

```text
SECRET_KEY configured: True
POSTGRES_PASSWORD configured: True
```

## Integration follow-up

- Compose configuration validation passed. The local data directory was absent before first startup.
- Live registration and fresh logins confirmed database connectivity. The patient and approved pharmacy accounts survived container recreation. See [authentication results](john-auth.md).

## Remaining checks

- Review which variables the web service needs and limit its access accordingly.
- In AWS Academy, identify the available EC2 instance role and document permitted and denied operations against the team's approved test resources. No AWS permissions were tested here.

## References and contribution disclosure

John ran the Docker and PowerShell checks locally. OpenAI Codex helped prepare the commands, interpret the supplied output and draft this report. The pharmacy document follow-up ran separately on isolated PostgreSQL with mock storage. Its Docker image and AWS integration remain unverified.

See the [team Docker setup](../../compose.yaml), [image instructions](../../app/Dockerfile), [Dockerfile reference](https://docs.docker.com/reference/dockerfile/) and [IAM test plan](john-iam.md).
