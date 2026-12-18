#!/usr/bin/env bash
# Run every check CI runs, locally. Needs: docker compose services up (infra/docker-compose.yml), uv, pnpm.
#   ./scripts/check.sh            all
#   ./scripts/check.sh api|web|scanner
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
what="${1:-all}"

api() {
  echo "== API: lint, format, migrations, tests"
  cd "$ROOT/apps/api"
  uv sync --frozen
  uv run ruff check .
  uv run ruff format --check .
  REQUIRE_TEST_DB=1 uv run pytest -q
}

web() {
  echo "== Web: lint, typecheck, build"
  cd "$ROOT/apps/web"
  pnpm install --frozen-lockfile
  pnpm lint
  pnpm typecheck
  pnpm build
}

scanner() {
  echo "== Scanner: typecheck, verifier tests (shared QR vectors), Android bundle"
  cd "$ROOT/apps/scanner"
  pnpm install --frozen-lockfile
  pnpm typecheck
  pnpm test
  EXPO_OFFLINE=1 pnpm export:android >/dev/null
  rm -rf dist
}

case "$what" in
  api) api ;; web) web ;; scanner) scanner ;;
  all) (api); (web); (scanner) ;;
  *) echo "usage: $0 [all|api|web|scanner]" >&2; exit 2 ;;
esac
echo "== All checks passed ($what)"
