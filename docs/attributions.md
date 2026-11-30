# Licensing and attributions

The application, prose, diagrams and deterministic data generator were created for this repository. The screenshots show the synthetic lab. The UI uses system fonts, and the generated PDFs refer to a standard font by name. No font program, stock image or third-party executable is included in the proposed public tree.

| Material | License terms |
| --- | --- |
| Original software | MIT for original Python, JavaScript, CSS, HTML, SQL, tests and build and workflow files. Copyright © 2026 Gabriel Gherciu. [MIT license](../LICENSE) |
| Documentation and screenshots | CC BY 4.0 for original prose, diagrams, generated API references and captures of the synthetic lab. Copyright © 2026 Gabriel Gherciu where applicable. [Official legal text](../demo/LICENSE-CC-BY-4.0.txt) |
| Synthetic data | CC BY 4.0 for fixtures and embedded originals and evaluation records, covering rights the owner can grant. The generator is software under MIT. [CC BY 4.0 legal code](https://creativecommons.org/licenses/by/4.0/legalcode) |
| Third-party material | Upstream terms apply to dependencies installed from their own distributions. Published material consists of source and the standalone demo. Binary packages, automation executables and container images are outside that scope. |

Attribute the original materials to Gabriel Gherciu, identify Enterprise Knowledge Platform as the source and indicate changes when required under CC BY 4.0. The notices apply only to rights that can be granted. The static demo carries both license texts and a separate attribution notice. [Demo notice](../demo/ATTRIBUTION.txt)

## Dependency review

- Python uses PSF-2.0. FastAPI and the MCP Python SDK use MIT. [Python](https://docs.python.org/3/license.html) · [FastAPI](https://github.com/fastapi/fastapi/blob/master/LICENSE) · [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk/blob/main/LICENSE)
- PostgreSQL uses the PostgreSQL License. Installed psycopg and psycopg-binary metadata declares LGPL-3.0-only. Bundled binary libraries may carry other upstream terms. [PostgreSQL](https://www.postgresql.org/about/licence/) · [Psycopg](https://github.com/psycopg/psycopg)
- VersityGW and boto3/botocore use Apache-2.0. pypdf declares BSD-3-Clause. CSV handling uses Python's standard library. [VersityGW](https://github.com/versity/versitygw/blob/main/LICENSE) · [boto3](https://github.com/boto/boto3/blob/develop/LICENSE) · [pypdf](https://github.com/py-pdf/pypdf/blob/main/LICENSE)
- Playwright and Playwright Core use Apache-2.0. axe-core uses MPL-2.0, and the optional fsevents dependency uses MIT. These packages only run in the verification environment. [Browser lockfile](../tests/browser/package-lock.json)
- Inspected Python dependencies declare MIT, MIT-0, Apache-2.0, BSD variants and PSF-2.0, with certifi under MPL-2.0 and python-dateutil offering Apache-2.0 or BSD terms. [Python lockfile](../uv.lock) · [python-dateutil](https://github.com/dateutil/dateutil/blob/master/LICENSE)
- Native packages, image startup helpers and scanners are acquired independently and keep their own terms. Image distribution would require a separate notice and package review. [su-exec](https://github.com/ncopa/su-exec) · [Gitleaks](https://github.com/gitleaks/gitleaks) · [Trivy](https://github.com/aquasecurity/trivy)
