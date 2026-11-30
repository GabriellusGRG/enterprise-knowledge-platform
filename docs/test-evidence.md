# Verification evidence

Executed on 30 November 2026. Dataset seed `48175`. The reference run used isolated Docker Compose projects on native Linux x86_64 with Docker 29.10.0, Compose 5.8.0, Python 3.13.18, PostgreSQL 17.12 and VersityGW 1.11.0. The two Compose projects had distinct credentials, networks and volumes. The browser checks used Chrome 157.0.8103.78 with the live and static endpoints reached through loopback SSH forwarding.

| Check | Command or entry point | Observed result |
| --- | --- | --- |
| Unit and integration | `sh scripts/compose-acceptance.sh` | 24 passed, including format validation, REST reads and denials, content-addressed object keys, role grants, stdio MCP calls, provenance and evaluation cases. |
| Initial import and retry | `python -m ekp ingest` inside the worker | 148 published, one duplicate linked, two quarantined and three held for review. Two HTTP 503s preceded successful retrieval of one attachment. |
| Replay | Same source revision and worker | 154 unchanged. Counts from the source, document and version relations and the S3 inventory stayed unchanged. |
| Upstream update | Recreate source with `EKP_PHASE=updated`, then run the worker with `--no-deps` | Two published, one content duplicate retained with new provenance, 151 unchanged. WO-001 closed, the updated report appeared and a corrected note left the review queue. |
| Fixture reproducibility | Fixture comparison in the Compose acceptance script | The 34-version initial and 36-version updated snapshots matched the checked-in exports byte-for-byte. |
| Backup and isolated restore | `python -m ekp backup`, `restore` and `verify-backup` in separate Compose projects | 14 tables, 566 rows and 75 objects verified. Zero unreferenced objects. Search, original digest, branch scope and review decisions passed after restore. |
| Browser and responsive | `node tests/browser/smoke.cjs` across both modes | Nine static sections, filter and replay interactions, provenance, original PDF digest, live branch scope, token rejection, audit denial and disconnect passed. No unexpected static-origin requests or browser errors in the flow. |
| Accessibility | Automated axe-core checks, browser assertions and screenshot inspection | No reported WCAG A/AA axe violations in the sampled overview, document, mobile queue and live search states. Responsive widths 320, 390, 768, 1024 and 1440 were exercised. |
| OpenAPI and artifacts | `scripts/export-openapi.py --check` and `python3 scripts/check-release.py` | Both specs matched the runtime contracts. Verified approved fixture originals, synthetic PDF markers, screenshot PNG metadata and expected public file types. |
| Secrets and dependency audit | Official checksum-verified Gitleaks 8.30.1, `pip-audit` against the locked export and `npm audit` | No Gitleaks working-directory findings, no reported Python advisories and no reported browser-tool dependency advisories at run time. Generated credentials were absent in the captured four browser laboratory service logs. |
| Image scan | Official checksum-verified Trivy 0.76.2 with vulnerability scan at High/Critical | No Critical findings. The application image has 56 High Debian package/advisory matches across 13 unique IDs with no fixed version reported. PostgreSQL and Versity had zero High/Critical findings. |
| CI | [Laboratory workflow](../.github/workflows/ci.yml) | Build, acceptance, recovery, artifact checks and browser steps have local or Linux evidence. Hosted Actions and commit history verification await authorized publication and the first commit. |

## Reproduced excerpts

```text
{"counts":{"duplicate":1,"published":148,"quarantined":2,"review":3},"id":1,"state":"completed"}
{"counts":{"unchanged":154},"id":2,"state":"completed"}
{"counts":{"duplicate":1,"published":2,"unchanged":151},"id":4,"state":"completed"}
Demo fixtures verified byte-for-byte.
{"verified_objects":75,"verified_rows":566,"verified_tables":14}
Restored search, integrity, branch scope, upstream correction and audited manual review passed.
```

The browser [gallery](screenshots/README.md) shows the states exercised over SSH. PNGs and fixtures contain synthetic records. Browser access review includes automated checks in representative states and visual inspection. It does not certify all assistive technology combinations.

## Portable file checksums

```text
4e54f6717d3c27bb890ed91dbee360de4363a28948304130479d4cd3b23c6c2c  demo/assets/fixture-base.json
617e69ccdcbf0608a76fb42be03e4bb96ca06d288c6362e3506e83e64b164fd6  demo/assets/fixture-updated.json
1265ff7e2b9ed9402954225390551e7078e57f66a04530a266cb5d85d9560144  docs/openapi-company.json
07ea8a42b15632f6963fe51dd7a660618d7e51ff3f5c9c5af8e7922d63512dd2  docs/openapi-source.json
61ee808d2081a883ea34321505b60a1e177367201c825942a837cb1b4b732a7a  uv.lock
```

## Image scan decisions

The first application scan found fixable entries from Debian and the included audit toolchain. The release build updates the affected library, keeps the locked test group and leaves the audit toolchain outside the image. The final Python target reports zero High/Critical matches. The PostgreSQL base initially reported a Critical in its bundled Go privilege-switch binary. The final build applies Alpine updates, removes that executable in a separate layer and uses `su-exec` through the existing entrypoint. The resulting image passed a repeated full acceptance and scan. Residual application advisories are listed in `docs/security.md`.

## Earlier workstation results

The macOS native laboratory returned 24 passing tests and verified 14 tables, 569 rows and 75 objects on its separate restore target. Its additional replay attempts created three extra job/audit records compared with the repeatable Linux acceptance case. An early Linux VM attempt identified the need to preserve the selected source phase with `--no-deps`. Its image scan ran out of space during vulnerability database extraction. The reference Linux run completed the acceptance and image checks on the server.

## Pre-publication review

The final pre-commit review ran on native Linux. The stricter Docker build context built successfully, and the 14 unit cases relevant to that change passed. Both OpenAPI schemas matched runtime output. The seeded generator matched the customer and work-order projections and all 34 initial and 36 updated embedded originals. The application and database behavior were unchanged, so the earlier Compose integration, browser and restore results remain the reference evidence for those paths.

Both workflow files passed actionlint 1.7.12. Node 22.23.4 installed the locked browser test dependencies and npm reported zero advisories. Mermaid parsed the README diagram, architecture flowchart and ERD. The release check validated the inventory against the Git index and inspected relative links and eight PNGs. The Pages artifact served exactly five byte-matching files under the repository URL prefix, with backend and private file probes returning 404. The publication workflow is manual and the deployment input defaults to false.

At the pre-publication stage the checks were local. Hosted and public results are recorded below. Gitleaks inspected the candidate source and staged content before the first commit. Commit-history checks apply after a history exists. [CI workflow](../.github/workflows/ci.yml) · [Pages workflow](../.github/workflows/pages.yml) · [Public inventory](../versionable-files.txt) · [Residual findings](residual-vulnerabilities.md)

## Public release verification

The first hosted run passed the locked Python and OpenAPI checks, source and history scans, dependency audits, Docker Compose build, 24 application checks, fixture replay, isolated recovery and both browser modes. It verified 14 tables, 566 rows and 75 objects after restore. [Hosted CI run](https://github.com/GabriellusGRG/enterprise-knowledge-platform/actions/runs/46454131087)

The package-only Pages run published no site. The subsequent GitHub Actions deployment used the protected `github-pages` environment and OIDC. Anonymous checks matched the eight deployed paths against the Git source and Actions artifact, and confirmed HTTP 404 for backend and configuration paths. [Package-only run](https://github.com/GabriellusGRG/enterprise-knowledge-platform/actions/runs/46454212360) · [Public deployment](https://github.com/GabriellusGRG/enterprise-knowledge-platform/actions/runs/46454914454) · [Live demo](https://gabriellusgrg.github.io/enterprise-knowledge-platform/)

Anonymous Chromium checks covered the rendered repository README, Mermaid, screenshots, case studies, licenses and the nine demo sections. The demo checks exercised search, filters, ingestion states, provenance, synthetic PDF download and SHA-256, widths from 320 to 1440 pixels, and requests limited to expected Pages assets. The browser-only demo retains the validated fixture boundary. [Current CI workflow](../.github/workflows/ci.yml) · [Current Pages workflow](../.github/workflows/pages.yml)
