#!/bin/sh
# Run on a native worktree with Python 3 and Docker Compose.
set -eu
scratch=$(mktemp -d)
primary=ekp-check-$(basename "$scratch" | tr -cd '[:alnum:]' | tr '[:upper:]' '[:lower:]')
target=${primary}-restore

lab() { docker compose -p "$primary" --env-file "$scratch/main.env" "$@"; }
isolated() { docker compose -p "$target" --env-file "$scratch/restore.env" "$@"; }
cleanup() {
  lab down -v --remove-orphans >/dev/null 2>&1 || true
  isolated down -v --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$scratch"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
python3 scripts/make_env.py --offset "${EKP_ACCEPTANCE_OFFSET:-200}" "$scratch/main.env"
python3 scripts/make_env.py --offset 500 "$scratch/restore.env"
runner="$(id -u):$(id -g)"
case "$(docker info --format '{{json .SecurityOptions}}')" in
  *name=rootless*) runner=0:0 ;;
esac
mkdir "$scratch/artifacts"
lab build api db
lab up -d --wait db objects source
lab run --rm -T maintenance
lab up -d --wait api
lab run --rm -T --no-deps ingest
lab run --rm -T --no-deps --user "$runner" -v "$scratch/artifacts:/artifacts" maintenance python -m ekp export /artifacts/fixture-base.json
lab run --rm -T --no-deps ingest
lab run --rm -T --no-deps checks

EKP_PHASE=updated lab up -d --wait source
lab run --rm -T --no-deps ingest
lab run --rm -T --no-deps --user "$runner" -v "$scratch/artifacts:/artifacts" maintenance python -m ekp export /artifacts/fixture-updated.json

if [ -n "${EKP_FIXTURE_OUTPUT:-}" ]; then
  cp "$scratch/artifacts/fixture-base.json" "$scratch/artifacts/fixture-updated.json" "$EKP_FIXTURE_OUTPUT/"
else
  cmp demo/assets/fixture-base.json "$scratch/artifacts/fixture-base.json"
  cmp demo/assets/fixture-updated.json "$scratch/artifacts/fixture-updated.json"
  printf '%s\n' 'Demo fixtures verified byte-for-byte.'
fi

lab run --rm -T --no-deps --user "$runner" -v "$scratch/artifacts:/artifacts" maintenance python -m ekp backup /artifacts/backup
isolated up -d db objects
isolated run --rm -T maintenance
isolated run --rm -T --no-deps --user "$runner" -e EKP_RESTORE_ISOLATED=1 -v "$scratch/artifacts:/artifacts:ro" maintenance \
  python -m ekp restore /artifacts/backup
isolated run --rm -T --no-deps --user "$runner" -v "$scratch/artifacts:/artifacts:ro" maintenance python -m ekp verify-backup /artifacts/backup
isolated run --rm -T --no-deps checks python -m tests.verify_recovery

# An optional browser check runs against the same Compose API and a standalone static server.
if [ "${EKP_BROWSER_TEST:-0}" = 1 ]; then
  (
    set -a
    . "$scratch/main.env"
    set +a
    EKP_STATIC_PORT=${EKP_STATIC_PORT:-8780}
    export EKP_STATIC_URL="http://127.0.0.1:$EKP_STATIC_PORT"
    python3 -m http.server "$EKP_STATIC_PORT" --bind 127.0.0.1 --directory demo > "$scratch/static.log" 2>&1 &
    server=$!
    trap 'kill "$server" 2>/dev/null || true' EXIT INT TERM
    for _ in $(seq 1 20); do
      if curl -fsS "$EKP_STATIC_URL/" >/dev/null 2>&1; then break; fi
      sleep .2
    done
    node tests/browser/smoke.cjs
  )
fi
