# Security and threat model

## Trust boundaries and verified controls

| Boundary | Exposure addressed | Control and check |
| --- | --- | --- |
| Client to Company API | Anonymous, wrong-branch and wrong-operation requests | Random lab bearer tokens, fixed branch scope and auditor-only operational views. Integration tests cover 401, 403, 404 and invalid inputs. |
| API to PostgreSQL | Writes from the reader and unrestricted filtering | Separate reader, worker and provisioning roles. Bound SQL values and allowlisted projection identifiers. Direct privilege checks demonstrate write denial. |
| API and worker to S3 | Broad object access and unintended deletion | Separate reader, writer and administrator credentials. Bucket policy denies reader writes and worker deletes. Company API accepts numeric version IDs and uses validated server-side digest keys. |
| Synthetic source to publication | Wrong content type, incomplete metadata, conflicting links and oversized inputs | Bounded fetch, format checks, digest check, foreign keys, quarantine and a human review queue. Object paths are generated from hashes. |
| Published text to browser or model | Browser markup execution and instructions disguised as evidence | UI constructs text nodes and applies a self-only content policy. MCP labels source-controlled text. The optional client passes evidence as quoted data and stores no model output. |
| Export to public demo | Live endpoints, credentials and private artifacts | Static export uses a defined synthetic projection, parsed screenshot metadata and original hash verification. The live app does not serve static fixture files. |
| Backup to isolated target | Accidental overwrite and missing or altered objects | New database and bucket, separately generated credentials, source lock, dump and object hashes, post-restore verification. |

The PostgreSQL image keeps the official pinned PostgreSQL base and applies Alpine security updates. Its entrypoint invokes the distribution’s `su-exec` for the switch to the PostgreSQL service user. See the [official entrypoint](https://github.com/docker-library/postgres/blob/master/docker-entrypoint.sh) and [su-exec](https://github.com/ncopa/su-exec).

The Compose API port listens on IPv4 loopback. PostgreSQL, the simulator and S3 have no published host ports. App containers run without their Linux capabilities, as a nonroot user with a read-only root filesystem, and use explicit CPU, memory and process limits. The application is intended for a local lab or SSH transport to loopback. The source adapter expects the configured synthetic endpoint. Keep generated credentials and bundles outside version control and cloud-synced locations.

## Residual risks

- Tokens are shared lab roles. A production design would use individual identities, rotation, policy review and encrypted transport across hosts. Container administrators can read their service environments.
- Audit events are append-only for the worker under the supplied grants. Database owners can change history. The lab makes no tamper-resistance claim.
- File limits and a container resource ceiling reduce the impact of malformed data. Inline PDF parsing and process-level isolation require reevaluation before accepting hostile uploads.
- PostgreSQL and S3 use a single-writer convention for consistency. An out-of-band S3 client can violate the convention. Objects beyond the manifest are counted during backup and excluded from restore.
- Model instructions and untrusted-text labels set a handling boundary. An inference endpoint may still produce a wrong answer and must not determine access or canonical facts.
- Security scans are point-in-time checks for known issues. The application image reported 56 High Debian package/advisory matches across the 13 IDs below. The scanner reported no fixed version for those image packages. Keep the lab local and reassess the findings before any runtime release. See the [verification evidence](test-evidence.md).

See the [per-advisory exposure and mitigation assessment](residual-vulnerabilities.md).
