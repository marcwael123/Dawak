"""Version-specific storage for pharmacy verification documents."""
import re
from functools import cached_property

import boto3
import click
from botocore.config import Config
from flask import current_app
from flask.cli import with_appcontext
from werkzeug.exceptions import ServiceUnavailable

from .db import transaction


def validate_key(key):
    if not re.fullmatch(r"pharmacy-verification/[0-9a-f]{32}\.pdf", key):
        raise ValueError("Invalid verification object key.")


class S3Documents:
    def __init__(self, bucket, region):
        self.bucket = bucket
        self.region = region

    @cached_property
    def client(self):
        return boto3.client("s3", region_name=self.region, config=Config(
            signature_version="s3v4", connect_timeout=3, read_timeout=8,
            retries={"total_max_attempts": 2},
        ))

    def put_private(self, key, data):
        validate_key(key)
        if self.client.get_bucket_versioning(Bucket=self.bucket).get("Status") != "Enabled":
            raise ValueError("Verification bucket versioning must be enabled.")
        return self.client.put_object(
            Bucket=self.bucket, Key=key, Body=data, ContentType="application/pdf",
            ServerSideEncryption="AES256", IfNoneMatch="*",
        ).get("VersionId")

    def object_version(self, key, version):
        validate_key(key)
        if not version or version.lower() == "null" or not version.isprintable():
            raise ValueError("A versioned verification document is required.")
        return {"Bucket": self.bucket, "Key": key, "VersionId": version}

    def delete_version(self, key, version):
        self.client.delete_object(**self.object_version(key, version))

    def verify_version(self, key, version):
        metadata = self.client.head_object(**self.object_version(key, version))
        if (metadata.get("VersionId") != version or metadata.get("ContentType") != "application/pdf"
                or not 0 < metadata.get("ContentLength", 0) <= 5 * 1024 * 1024):
            raise ValueError("Stored verification PDF did not match the expected metadata.")

    def presign(self, key, version):
        params = self.object_version(key, version)
        params.update(ResponseContentType="application/pdf",
                      ResponseContentDisposition='attachment; filename="verification.pdf"',
                      ResponseCacheControl="no-store")
        return self.client.generate_presigned_url("get_object", Params=params, ExpiresIn=60)


def get_storage():
    store = current_app.extensions.get("pharmacy_documents")
    if store is None:
        raise ServiceUnavailable("Verification document storage is unavailable.")
    return store


@click.command("reconcile-document")
@click.argument("key")
@click.argument("version")
@click.option("--delete", is_flag=True, help="Delete an exact version after confirming it is unreferenced.")
@with_appcontext
def reconcile_document(key, version, delete):
    """Check one logged object version against the registration database."""
    try:
        validate_key(key)
        with transaction() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))
            if connection.execute("""
                SELECT 1 FROM pharmacy_documents WHERE s3_object_key = %s AND s3_version_id = %s
            """, (key, version)).fetchone():
                raise click.ClickException("This version is referenced by a pharmacy application.")
            if delete:
                get_storage().delete_version(key, version)
    except click.ClickException:
        raise
    except Exception:
        raise click.ClickException("Document reconciliation failed. Check configuration and permissions.") from None
    click.echo("Unreferenced version deleted." if delete else "Unreferenced version. Dry run only.")


def init_app(app):
    bucket = app.config["S3_BUCKET_NAME"]
    if bucket:
        app.extensions["pharmacy_documents"] = S3Documents(bucket, app.config["AWS_REGION"])
    app.cli.add_command(reconcile_document)
