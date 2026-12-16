# Dawak IAM permission matrix and lab checklist

John George · CSE363 · 16 December 2026 · Planning only

No AWS account settings, resources or permission outcomes have been verified. John leads IAM testing during the shared deployment. Marc coordinates EC2, Abdelrahman coordinates S3, and the team must agree on the bucket, Region, encryption and key prefix first.

## Proposed grants

Use a lab-approved EC2 instance role with temporary credentials. Check whether the lab mandates a pre-provisioned role. Record inherited permissions and any restrictions on changing them. An instance role applies to workloads using those credentials. Flask must separately enforce user roles and document ownership.

The proposed application object scope is `arn:aws:s3:::<bucket>/pharmacy-verification/*`. Substitute the actual lab bucket. Use synthetic objects only. Keep Block Public Access enabled and verify versioning before any submission.

| Operation | Principal and action | Resource | Intended result |
|---|---|---|---|
| Submit a single private PDF | Application role, s3:PutObject | Verification prefix | Allow. Capture a non-null VersionId. |
| Retrieve the version authorized for review | Review service, s3:GetObjectVersion | Verification prefix | Allow only after application authorization. Use a version-specific request. |
| Compensate a failed registration | Cleanup identity, s3:DeleteObjectVersion | Verification prefix | Allow a targeted test version only. See separation below. |
| Read an unspecified latest version | Application, s3:GetObject | Verification prefix | No grant proposed. |
| Unversioned delete | Application, s3:DeleteObject | Verification prefix | No grant proposed. |
| List the bucket or versions | Application, s3:ListBucket or s3:ListBucketVersions | Bucket ARN | No grant proposed. A separate reconciliation operator may need restricted listing. |
| Read or write unrelated objects | Application, any object operation | Outside the prefix | Deny in effective permissions. |
| Change public access, bucket policy or IAM | Application | Bucket or account | No management permissions. Review policies without changing live settings. |

**Decision before deployment.** The current registration contract calls delete_version synchronously. Granting that operation directly to the web role would let it delete other versions under the same prefix. Prefer a separately authorized cleanup service that verifies the exact key/version has no committed reference. If the lab only provides a shared role, document its actual effective access. Do not claim separation based on Flask roles alone. A role serving both upload and admin review may need both grants. For SSE-KMS, agree on the key policy and required KMS permissions before testing.

## Practical session record

1. John records the instance role, lab constraints, approved bucket settings and date. Confirm the caller from the application environment using `aws sts get-caller-identity` when the CLI is available. Redact identifiers in shared evidence.
2. Upload a synthetic PDF to a unique test key within the agreed prefix. Record the operation, HTTP outcome and version identifier. Have the review service retrieve that exact version and compare the content. Do not distribute presigned URLs.
3. Use a team-owned pre-created synthetic object outside the prefix for a read-only negative test. Test anonymous access to the private synthetic object. Record each actual response. A missing object or credentials error does not prove a policy denial.
4. On a disposable test key with two versions, request removal of the unreferenced test version via the approved cleanup identity. Confirm the retained version remains readable. Never test deletion on real documents.
5. Record surprises, stop on unexpected privilege and coordinate cleanup with the service owner. Do not widen role permissions to force a pass.

| Check | Expected | Observed | Evidence |
|---|---|---|---|
| Instance identity | Approved lab role | Pending | Pending |
| Versioned upload | Success with version ID | Pending | Pending |
| Approved review | Exact version readable | Pending | Pending |
| Unrelated prefix read | Access denied | Pending | Pending |
| Anonymous private object read | Access denied | Pending | Pending |
| Cleanup test | Only target version removed | Pending | Pending |

Suggested evidence folder is `docs/evidence/john/iam/`. Keep account identifiers, secrets, signed URLs and personal documents out of screenshots. Compare the observed results with the matrix before signing off.

## References

- [AWS S3 operations and policy actions](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-with-s3-policy-actions.html)
- [S3 PutObject and version IDs](https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutObject.html)
- [S3 DeleteObject and version-specific deletion](https://docs.aws.amazon.com/AmazonS3/latest/API/API_DeleteObject.html)
- [EC2 instance roles](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/iam-roles-for-amazon-ec2.html)

Codex assisted with planning and drafting. John will perform and document the live tests during the shared lab.

The integration adapter checks bucket versioning with `s3:GetBucketVersioning` before upload and uses a version-specific HEAD check during approval. Confirm those actions in the effective lab policy along with the originally listed grants. See the [integration report](../final-application-integration.md) for the exact-version reconciliation workflow.
