#!/usr/bin/env bash
# A temporary public preview of the Lab on SAMPLE data, through a Cloudflare quick tunnel.
#
#   make preview                 start it; prints the https://….trycloudflare.com address
#   Ctrl-C                       stop it: the tunnel, the app and the API all shut down
#   PREVIEW_NO_TUNNEL=1 make preview   everything but the tunnel (check it locally first)
#
# What the preview is, and is not:
#   - Its own API process on 127.0.0.1:${PREVIEW_API_PORT:-8010}, on a separate data folder
#     (.preview-data) seeded with the synthetic test collection. Your photographs in data/
#     are never opened by it. Your normal API on 8000 (if running) is not touched.
#   - Read-only: the API refuses every upload, edit, delete and render (403), and its
#     /docs and /openapi.json are switched off.
#   - Only the built app (vite preview, port ${PREVIEW_APP_PORT:-4173}) goes through the tunnel; it
#     forwards /api to the preview API. Nothing else on this machine is reachable.
#   - No environment variables, keys or files are sent: the tunnel carries HTTP requests
#     for those two processes only. Anyone with the address can view the sample collection
#     while the tunnel runs. The address changes every time.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/backend/.venv/bin/python"
DATA="$ROOT/.preview-data"
API_PORT="${PREVIEW_API_PORT:-8010}"
APP_PORT="${PREVIEW_APP_PORT:-4173}"
LOG="$(mktemp -t wardrobe-preview.XXXXXX)"
PIDS=""

say() { printf '\n%s\n' "$*"; }
die() { printf '\npreview: %s\n' "$*" >&2; exit 1; }

cleanup() {
  for pid in $PIDS; do kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
  rm -f "$LOG"
  say "Preview stopped: tunnel closed, app and API shut down."
}
trap cleanup EXIT
trap 'exit 130' INT TERM

[ -x "$PY" ] || die "run 'make setup' first"
if [ -z "${PREVIEW_NO_TUNNEL:-}" ] && ! command -v cloudflared >/dev/null 2>&1; then
  die "cloudflared is not installed. On a Mac: brew install cloudflared"
fi

port_free() {
  "$PY" - "$1" <<'EOF'
import socket, sys
s = socket.socket()
try:
    s.bind(("127.0.0.1", int(sys.argv[1])))
except OSError:
    sys.exit(1)
finally:
    s.close()
EOF
}
port_free "$API_PORT" || die "port $API_PORT is in use (set PREVIEW_API_PORT to another)"
port_free "$APP_PORT" || die "port $APP_PORT is in use (set PREVIEW_APP_PORT to another)"

if [ ! -f "$DATA/lab.sqlite3" ]; then
  say "Seeding the sample collection (synthetic images, no photographs) in .preview-data …"
  (cd "$ROOT/backend" && "$PY" scripts/seed_fixtures.py "$DATA")
fi

say "Building the app …"
npm --prefix "$ROOT/frontend" run -s build

say "Starting the read-only API on 127.0.0.1:$API_PORT …"
(cd "$ROOT/backend" && env WARDROBE_LAB_DATA_DIR="$DATA" WARDROBE_LAB_READ_ONLY=1 \
  WARDROBE_LAB_PORT="$API_PORT" "$PY" -m wardrobe_lab.main) &
PIDS="$PIDS $!"

# Wait for the API, and refuse to go on unless it says it is read-only.
ok=""
for _ in $(seq 1 60); do
  health="$("$PY" - "$API_PORT" <<'EOF' 2>/dev/null || true
import json, sys, urllib.request
with urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/api/health", timeout=1) as r:
    print(json.load(r).get("read_only"))
EOF
)"
  if [ "$health" = "True" ]; then ok=1; break; fi
  sleep 0.5
done
[ -n "$ok" ] || die "the preview API did not start read-only; not opening a tunnel"

say "Starting the app on 127.0.0.1:$APP_PORT …"
(cd "$ROOT/frontend" && env WARDROBE_LAB_API="http://127.0.0.1:$API_PORT" \
  __VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS=".trycloudflare.com" \
  npx --no-install vite preview --port "$APP_PORT") &
PIDS="$PIDS $!"
sleep 2

if [ -n "${PREVIEW_NO_TUNNEL:-}" ]; then
  say "Local check only: http://127.0.0.1:$APP_PORT  (Ctrl-C to stop)"
  wait
  exit 0
fi

say "Opening the Cloudflare quick tunnel …"
cloudflared tunnel --no-autoupdate --url "http://127.0.0.1:$APP_PORT" >"$LOG" 2>&1 &
PIDS="$PIDS $!"

url=""
for _ in $(seq 1 60); do
  url="$(grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' "$LOG" | head -n 1 || true)"
  [ -n "$url" ] && break
  sleep 0.5
done
[ -n "$url" ] || { cat "$LOG" >&2; die "no tunnel address from cloudflared (see above)"; }

cat <<EOF

  ─────────────────────────────────────────────────────────────
  Preview (sample data, read-only):  $url
  It can take up to a minute before the address answers.
  Press Ctrl-C here to close the tunnel and stop the preview.
  ─────────────────────────────────────────────────────────────

EOF
wait
