#!/usr/bin/env bash
# Start the backend and the frontend together; Ctrl-C stops both.
# Keycloak and Ollama must already be running: this script checks them but never starts them.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$ROOT/.env"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "No .env at $ROOT; create it first (see readme.md)." >&2
  exit 1
fi

# Read only the non-secret keys this script needs, so no secret is ever printed or exported.
setting() {
  local value
  value="$(grep -E "^$1=" "$ENV_FILE" | tail -n 1 | cut -d= -f2- | tr -d '\r' || true)"
  # As the backend and Node read .env: drop an inline comment, surrounding spaces and quotes.
  value="$(printf '%s' "$value" | sed -E 's/[[:space:]]+#.*$//; s/^[[:space:]]+//; s/[[:space:]]+$//')"
  value="${value#[\"\']}"
  value="${value%[\"\']}"
  if [[ -z "$value" ]]; then
    echo "$1 is not set in .env" >&2
    exit 1
  fi
  printf '%s' "$value"
}

KEYCLOAK_URL="$(setting KEYCLOAK_URL)"
KEYCLOAK_REALM="$(setting KEYCLOAK_REALM)"
OLLAMA_URL="$(setting OLLAMA_URL)"
BACKEND_URL="$(setting BACKEND_URL)"
WEB_PORT="$(setting WEB_PORT)"
BACKEND_PORT="${BACKEND_URL##*:}"
BACKEND_PORT="${BACKEND_PORT%%/*}"

for tool in uv npm curl; do
  if ! command -v "$tool" >/dev/null; then
    echo "$tool is not installed." >&2
    exit 1
  fi
done

reachable() { curl -fsS -o /dev/null --max-time 3 "$1"; }

if ! reachable "$KEYCLOAK_URL/realms/$KEYCLOAK_REALM/.well-known/openid-configuration"; then
  echo "Keycloak realm $KEYCLOAK_REALM is not reachable at $KEYCLOAK_URL." >&2
  echo "Start Keycloak first (for example: docker start keycloak), then run this again." >&2
  exit 1
fi
echo "Keycloak: realm $KEYCLOAK_REALM at $KEYCLOAK_URL"

if ! reachable "$OLLAMA_URL/api/tags"; then
  echo "Ollama is not reachable at $OLLAMA_URL. Start it (ollama serve), then run this again." >&2
  exit 1
fi
echo "Ollama: $OLLAMA_URL"

port_in_use() { lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1; }
for port in "$BACKEND_PORT" "$WEB_PORT"; do
  if port_in_use "$port"; then
    echo "Port $port is already in use; stop the server running there first." >&2
    exit 1
  fi
done

echo "Installing dependencies..."
(cd "$ROOT/backend" && uv sync --quiet)
(cd "$ROOT/frontend" && npm install --silent --no-audit --no-fund)

pids=()
stop() {
  trap - INT TERM EXIT
  echo
  echo "Stopping..."
  for pid in ${pids[@]+"${pids[@]}"}; do kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap stop INT TERM EXIT

(cd "$ROOT/backend" && exec uv run uvicorn scope.main:app --port "$BACKEND_PORT") &
pids+=($!)

# The backend reads the realm's definition role at start-up; wait until it answers.
for _ in $(seq 1 60); do
  if reachable "$BACKEND_URL/health"; then break; fi
  if ! kill -0 "${pids[0]}" 2>/dev/null; then
    echo "The backend stopped during start-up; see its messages above." >&2
    exit 1
  fi
  sleep 1
done
if ! reachable "$BACKEND_URL/health"; then
  echo "The backend did not answer at $BACKEND_URL within 60 seconds." >&2
  exit 1
fi

(cd "$ROOT/frontend" && exec npm start --silent) &
pids+=($!)

echo
echo "Open http://localhost:$WEB_PORT and sign in with a user of realm $KEYCLOAK_REALM."
echo "Press Ctrl-C to stop both servers."
# Stop both when either one exits (bash 3.2 on macOS has no "wait -n").
while kill -0 "${pids[0]}" 2>/dev/null && kill -0 "${pids[1]}" 2>/dev/null; do
  sleep 1
done
