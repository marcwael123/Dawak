"""Build a disposable MCP image with Linux mode-0600 sources and verify startup."""
import io
import json
import subprocess
import tarfile
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = f"dawak-mcp-permissions-{uuid.uuid4().hex[:10]}"


def docker(*args, **kwargs):
    return subprocess.run(["docker", *args], check=True, cwd=ROOT, **kwargs)


def main():
    context = io.BytesIO()
    with tarfile.open(fileobj=context, mode="w") as archive:
        for name in ("mcp/Dockerfile", "mcp/requirements.txt", "mcp/server.py", "app/agent_contract.py"):
            body = (ROOT / name).read_bytes()
            info = tarfile.TarInfo(name)
            info.size = len(body)
            info.mode = 0o600 if name.endswith(".py") else 0o644
            info.uid = info.gid = 0
            archive.addfile(info, io.BytesIO(body))
    docker("build", "-f", "mcp/Dockerfile", "-t", NAME, "-", input=context.getvalue())
    try:
        docker("run", "-d", "--network", "none", "--name", NAME, NAME, stdout=subprocess.DEVNULL)
        try:
            probe = """import json, os, pwd, stat, urllib.error, urllib.request
assert os.geteuid() == pwd.getpwnam('mcpuser').pw_uid != 0
for path in ('server.py', 'agent_contract.py'):
    info = os.stat(path)
    assert stat.S_IMODE(info.st_mode) == 0o644
    assert (info.st_uid, info.st_gid) == (os.getuid(), os.getgid())
with urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2) as response:
    assert json.load(response) == {'status': 'ok'}
try:
    urllib.request.urlopen('http://127.0.0.1:8000/mcp', timeout=2)
except urllib.error.HTTPError as error:
    assert error.code == 401
else:
    raise AssertionError('MCP accepted a request without authentication')
"""
            for _ in range(30):
                try:
                    docker("exec", NAME, "python", "-c", probe, capture_output=True)
                    break
                except subprocess.CalledProcessError as error:
                    last_error = error
                    time.sleep(1)
            else:
                raise RuntimeError(last_error.stderr.decode(errors="replace"))
            print("0600 build inputs, non-root ownership/mode, liveness and MCP authentication passed.")
        finally:
            docker("rm", "-f", NAME, stdout=subprocess.DEVNULL)
    finally:
        docker("image", "rm", NAME, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
