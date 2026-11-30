# Installation, operations and recovery

## Prerequisites and layout

Use Python 3 and a recent Docker Engine with Compose v2 or later. An isolated test requires free disk for the images and temporary volumes plus memory for two small stacks. The Compose manifest constrains each service. Browser verification requires Node.js, a locked Playwright dependency, and compatible Chromium or Chrome. The demo alone requires a static HTTP server.

Use a native Linux working tree for builds and validation. On a remote Linux machine, use SSH local forwarding for the Company interface and for an optional standalone preview. Keep configuration and backup files in a private directory outside the project.

```sh
labroot=$(mktemp -d)
python3 scripts/make_env.py "$labroot/lab.env"
docker compose --env-file "$labroot/lab.env" config --quiet
docker compose --env-file "$labroot/lab.env" up -d --wait --build db objects source
docker compose --env-file "$labroot/lab.env" run --rm maintenance
docker compose --env-file "$labroot/lab.env" run --rm --no-deps ingest
docker compose --env-file "$labroot/lab.env" up -d --wait api
curl -fsS http://127.0.0.1:8765/health
```

Use the auditor token to see pipeline, review and audit. Coast and ridge users see their own branch. Copy the token from the private file directly into the local login form. Preserve the same configuration for the lifetime of the volumes. For a dedicated remote machine forward `ssh -N -L 8765:127.0.0.1:8765 lab-host` from the workstation. If port 8765 is already in use, generate config with `--offset` and choose distinct ports at both ends of the tunnel.

## Repeat ingestion and review

Replay with `docker compose --env-file "$labroot/lab.env" run --rm --no-deps ingest`. To switch source phases, recreate only the simulated source, then run ingestion without dependency recreation.

```sh
EKP_PHASE=updated docker compose --env-file "$labroot/lab.env" up -d --wait source
docker compose --env-file "$labroot/lab.env" run --rm --no-deps ingest
```

The auditor can find a review record ID in **Review Queue** or `GET /v1/review`. Run the following with the correct synthetic record ID after consulting the candidate list. The worker records the operator decision and validates the candidate against current reference data.

```sh
docker compose --env-file "$labroot/lab.env" run --rm --no-deps ingest \
  python -m ekp review "$review_id" --order wo-001
```

Use `--dismiss` instead of `--order` to dismiss an observation. A corrected upstream revision can supersede the previous observation. The browser and MCP are read-only.

## Backup and recovery drill

`sh scripts/compose-acceptance.sh` creates distinct Compose projects and credentials for the source and restore target. It exports baseline and updated fixtures, backs up the source and restores the database and referenced objects into an empty target. The manifest hashes the custom-format logical dump, each object and the ordered contents of each table. Verification checks inventory, checksums, the row state, a restored document and its provenance before demonstrating a review decision.

For a manual drill, pass a private host directory to the maintenance service as a writable bind mount and run `python -m ekp backup /artifacts/backup`. Run the mount with an identity that can write to the directory. With rootful Docker use the host owner UID/GID. With rootless Docker use its mapped container root when it corresponds to the owning host user. Provision the target separately, mount the bundle read-only, set `EKP_RESTORE_ISOLATED=1` only for that isolated target, then run `python -m ekp restore /artifacts/backup` and `python -m ekp verify-backup /artifacts/backup` through its maintenance service. These commands trust a bundle from this lab. If a restore fails after writing, inspect the safe status output and use a fresh target for the next attempt.

The lock covers supported ingestion and review writers during inventory and dump. The backup excludes object orphans and separately reports their count. Target service credentials and S3 policy are provisioned afresh. The bundle contains synthetic application data and has no encryption layer. Treat it as a private artifact.

## Verification commands

```sh
sh scripts/compose-acceptance.sh
PYTHONPATH=. uv run --locked python scripts/export-openapi.py --check
python3 scripts/check-release.py
sh scripts/scan-gitleaks.sh
npm --prefix tests/browser ci --ignore-scripts
npx --prefix tests/browser playwright install chromium
EKP_BROWSER_TEST=1 sh scripts/compose-acceptance.sh
```

The full browser check covers both modes. Set `EKP_SCREENSHOTS` to save the observed states to an existing output directory. Set `EKP_BROWSER_BIN` to choose an installed compatible executable. The shell runner uses temporary project-specific volumes and removes them on exit. To regenerate the standalone fixtures, set `EKP_FIXTURE_OUTPUT` to a reviewed staging directory and compare the output before copying it into `demo/assets`.

## Troubleshooting and shutdown

| Symptom | Check and recovery |
| --- | --- |
| 401 or empty live workspace | Verify the role token matches this instance and the API responds on the tunnel. |
| Worker reports unavailable source | Verify the simulator is ready and check the latest job outcome. Retry within this lab. |
| Source revision does not advance | Verify the recreated simulator uses the updated phase. Start ingestion with `--no-deps` so Compose retains the chosen simulator. |
| S3 returns 403 | Check bucket provisioning and the intended role. Do not replace the application's role with administrator credentials. |
| Restore does not match the manifest | Verify the bundle before retrying and select a fresh isolated target. |
| Browser preview port already in use | Pick an unused host port and adjust the SSH local forward. |

Stop the main stack with `docker compose --env-file "$labroot/lab.env" down`. If the synthetic state is disposable and you intentionally want to remove these volumes, use the same named project and `down -v`. A fresh lab can be regenerated from the seed. Avoid host-wide cleanup operations.
