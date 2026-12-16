from unittest.mock import Mock, patch

from shared.document_storage import S3Documents
from test_application import ApplicationTestCase


class S3StorageTests(ApplicationTestCase):
    key = "pharmacy-verification/" + "a" * 32 + ".pdf"

    def setUp(self):
        super().setUp()
        self.store = S3Documents("synthetic-bucket", "us-east-1")
        self.store.client = Mock()

    def test_version_specific_upload_verify_presign_and_delete(self):
        client = self.store.client
        client.get_bucket_versioning.return_value = {"Status": "Enabled"}
        client.put_object.return_value = {"VersionId": "v1"}
        client.head_object.return_value = {"VersionId": "v1", "ContentType": "application/pdf", "ContentLength": 50}
        self.assertEqual(self.store.put_private(self.key, b"synthetic"), "v1")
        self.assertNotIn("ACL", client.put_object.call_args.kwargs)
        self.assertEqual(client.put_object.call_args.kwargs["IfNoneMatch"], "*")
        expected = {"Bucket": "synthetic-bucket", "Key": self.key, "VersionId": "v1"}
        self.store.verify_version(self.key, "v1")
        client.head_object.assert_called_once_with(**expected)
        self.store.presign(self.key, "v1")
        method = client.generate_presigned_url.call_args
        self.assertEqual(method.args, ("get_object",))
        for key, value in expected.items():
            self.assertEqual(method.kwargs["Params"][key], value)
        self.assertEqual(method.kwargs["ExpiresIn"], 60)
        self.store.delete_version(self.key, "v1")
        client.delete_object.assert_called_once_with(**expected)

    def test_reject_bad_versions_keys_and_unversioned_bucket(self):
        self.store.client.get_bucket_versioning.return_value = {}
        with self.assertRaises(ValueError):
            self.store.put_private(self.key, b"synthetic")
        self.store.client.put_object.assert_not_called()
        for key, version in ((self.key, "null"), ("outside/prefix", "v1")):
            with self.assertRaises(ValueError):
                self.store.presign(key, version)
        self.store.client.generate_presigned_url.assert_not_called()

    def test_missing_storage_fails_closed(self):
        self.app.config["ALLOW_TEST_REGISTRATION_WITHOUT_DOCUMENT"] = False
        self.assertEqual(self.client.get("/register/pharmacy").status_code, 503)

    def test_reconcile_checks_reference_before_delete(self):
        self.app.extensions["pharmacy_documents"] = self.store
        runner = self.app.test_cli_runner()
        args = ["reconcile-document", self.key, "v1"]
        with patch("shared.document_storage.transaction") as transaction:
            db = transaction.return_value.__enter__.return_value
            db.execute.return_value.fetchone.return_value = None
            self.assertEqual(runner.invoke(args=args).exit_code, 0)
            self.store.client.delete_object.assert_not_called()
            db.execute.return_value.fetchone.return_value = {"present": 1}
            self.assertEqual(runner.invoke(args=[*args, "--delete"]).exit_code, 1)
            self.store.client.delete_object.assert_not_called()
            db.execute.return_value.fetchone.return_value = None
            self.assertEqual(runner.invoke(args=[*args, "--delete"]).exit_code, 0)
            self.store.client.delete_object.assert_called_once()
