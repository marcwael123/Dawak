"""Exercise the Egyptian demo SQL in a disposable PostgreSQL container."""
import argparse
import subprocess
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = f"dawak-egypt-seed-test-{uuid.uuid4().hex[:10]}"
SEED = "seed-egypt-demo.sql"
REFRESH = "refresh-egypt-demo.sql"


def docker(*args, data=None, check=True):
    return subprocess.run(["docker", *args], input=data, check=check, capture_output=True)


def psql(sql, *variables, database="dawak", success=True):
    args = [item for var in variables for item in ("-v", var)]
    result = docker("exec", "-i", NAME, "psql", "-XAtq", "-v", "ON_ERROR_STOP=1",
                    "-U", "test_owner", "-d", database, *args, data=sql.encode(), check=False)
    if (result.returncode == 0) != success:
        raise AssertionError(result.stderr.decode())
    return result.stdout.decode().strip()


def file(name, *variables, **options):
    return psql((ROOT / "database" / name).read_text(encoding="utf-8"), *variables, **options)


def manifest(**options):
    return set(file("demo-record-manifest.sql", **options).splitlines())


def verify_application(image):
    probe = """import re, secrets
from app import create_app
from assistant_api import mint_token
from shared.db import get_db
app = create_app({"TESTING": True, "SECRET_KEY": secrets.token_hex(32),
                  "MCP_ENABLED": True, "MCP_SIGNING_KEY": secrets.token_hex(32)})
client = app.test_client()
origin = "https://localhost"
assert client.get("/ready", base_url=origin).status_code == 200
search = client.get("/search?q=Panadol", base_url=origin)
assert search.status_code == 200 and "Fictional demo branch" in search.text
assert "Fictional demo branches have synthetic prices and stock." in search.text
form = client.get("/login", base_url=origin).text
csrf = re.search(r'name="_csrf_token" value="([^"]+)"', form)[1]
for role in ("patient", "pharmacy"):
    response = client.post("/login", base_url=origin, data={
        "email": f"{role}-01@dawak-egypt-demo.invalid",
        "password": secrets.token_urlsafe(32), "_csrf_token": csrf,
    })
    assert response.status_code == 401
assert client.get("/reservations", base_url=origin).status_code == 401
with app.app_context():
    patient = get_db().execute("SELECT id FROM users WHERE email = %s",
                               ("patient-01@dawak-egypt-demo.invalid",)).fetchone()
    token = mint_token(patient["id"], "read", 60)
assert client.get("/internal/mcp/identity", base_url=origin,
                  headers={"Authorization": f"Bearer {token}"}).status_code == 403
assert app.test_cli_runner().invoke(args=[
    "issue-mcp-token", "patient-01@dawak-egypt-demo.invalid"
]).exit_code != 0
"""
    result = docker(
        "run", "--rm", "--network", f"container:{NAME}",
        "-e", "POSTGRES_DB=dawak", "-e", "DB_HOST=127.0.0.1",
        "-e", "DB_APP_USER=dawak_app", "-e", "DB_APP_PASSWORD=disposable-trust-only",
        "-e", "AWS_EC2_METADATA_DISABLED=true",
        image, "python", "-c", probe, check=False,
    )
    if result.returncode:
        raise AssertionError(result.stderr.decode())
    print("Restricted-role readiness and search work on the seeded database. Locked browser login, MCP token issuance and signed bearer use denied.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web-image", help="Also check Flask against the seeded database using this local image")
    args = parser.parse_args()
    docker("run", "-d", "--name", NAME, "--network", "none", "--tmpfs",
           "/var/lib/postgresql/data", "-e", "POSTGRES_HOST_AUTH_METHOD=trust",
           "-e", "POSTGRES_USER=test_owner", "-e", "POSTGRES_DB=dawak", "postgres:16-alpine")
    try:
        for _ in range(30):
            if docker("exec", NAME, "pg_isready", "-h", "127.0.0.1", "-U", "test_owner",
                      check=False).returncode == 0:
                break
            time.sleep(1)
        else:
            raise RuntimeError("Disposable database did not start")

        file("schema.sql")
        file("provision-runtime.sql")
        file("provision-mcp.sql")
        file("seed.sql")
        psql("""INSERT INTO pharmacy_documents (pharmacy_id, document_type, s3_object_key, s3_version_id)
                SELECT min(id), 'license', 'synthetic/reference', 'synthetic-version' FROM pharmacies;
                INSERT INTO medications (brand_name,generic_name,strength,dosage_form,manufacturer,country_of_origin,status)
                VALUES ('Panadol extra with optizorb formulation','PARACETAMOL + CAFFEINE','500 mg + 65 mg',
                        'Film Coated Tablets','Granules India Ltd.','India','approved');""")
        before = manifest()

        dump = docker("exec", NAME, "pg_dump", "-Fc", "-U", "test_owner", "dawak").stdout
        docker("exec", NAME, "createdb", "-U", "test_owner", "restore_check")
        docker("exec", "-i", NAME, "pg_restore", "--exit-on-error", "--single-transaction",
               "-U", "test_owner", "-d", "restore_check", data=dump)
        assert manifest(database="restore_check") == before

        file(SEED, success=False)
        assert manifest() == before
        psql("""INSERT INTO users (full_name,email,password_hash,phone,role)
                VALUES ('Unrelated','patient-01@dawak-egypt-demo.invalid','!','unrelated','patient');""",
             database="restore_check")
        collision = manifest(database="restore_check")
        file(SEED, "allow_egypt_demo=on", database="restore_check", success=False)
        assert manifest(database="restore_check") == collision

        psql("""CREATE FUNCTION fail_seed() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN RAISE EXCEPTION 'Simulated late reservation insert failure'; END $$;
                CREATE TRIGGER fail_seed BEFORE INSERT ON reservations FOR EACH STATEMENT EXECUTE FUNCTION fail_seed();""")
        file(SEED, "allow_egypt_demo=on", success=False)
        assert manifest() == before
        psql("DROP TRIGGER fail_seed ON reservations; DROP FUNCTION fail_seed();")

        file(SEED, "allow_egypt_demo=on")
        after = manifest()
        assert before <= after
        assert len(after - before) == 36 + 26 + 119 + 480 + 36
        assert file("verify-egypt-demo.sql") == "10|26|36|26|12|120|480|36|0|0"
        assert psql("""SELECT count(*) FROM users WHERE email LIKE '%@dawak-egypt-demo.invalid'
                       AND password_hash != '!'""") == "0"
        assert psql("""SELECT count(*) FROM reservations r JOIN users u ON u.id=r.patient_id
                       JOIN inventory_listings i ON i.id=r.inventory_listing_id
                       WHERE u.email LIKE '%@dawak-egypt-demo.invalid' AND r.unit_price<>i.price""") == "0"
        file(SEED, "allow_egypt_demo=on")
        assert manifest() == after

        stale_id = psql("""SELECT min(i.id) FROM inventory_listings i JOIN pharmacies p ON p.id=i.pharmacy_id
                           JOIN users u ON u.id=p.user_id WHERE u.email LIKE '%@dawak-egypt-demo.invalid'
                           AND p.status='approved' AND i.last_verified_at < now()-interval '48 hours'""")
        legacy_id = psql("SELECT min(id) FROM inventory_listings")
        file(REFRESH, f"demo_listing_ids={stale_id}")
        assert manifest() == after
        file(REFRESH, f"demo_listing_ids={stale_id},{legacy_id}", "apply_demo_refresh=on", success=False)
        assert manifest() == after
        non_timestamp = psql(f"SELECT to_jsonb(i)-'last_verified_at' FROM inventory_listings i WHERE id={stale_id}")
        file(REFRESH, f"demo_listing_ids={stale_id}", "apply_demo_refresh=on")
        assert psql(f"SELECT to_jsonb(i)-'last_verified_at' FROM inventory_listings i WHERE id={stale_id}") == non_timestamp
        refreshed = manifest()
        assert len(after - refreshed) == len(refreshed - after) == 1
        assert before <= refreshed
        assert psql(f"SELECT last_verified_at >= now()-interval '48 hours' FROM inventory_listings WHERE id={stale_id}") == "t"
        if args.web_image:
            verify_application(args.web_image)
        print("Backup/restore, opt-in, collision, late rollback, locked accounts, idempotency, row preservation and scoped freshness passed.")
    finally:
        docker("rm", "-f", NAME)


if __name__ == "__main__":
    main()
