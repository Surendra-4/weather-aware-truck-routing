#!/usr/bin/env bash
# Deploy the weather relay, Django API and React frontend.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT_DIR/.env"
if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

VERCEL_SCOPE_ARGS=()
if [[ -n "${VERCEL_SCOPE:-}" ]]; then
  VERCEL_SCOPE_ARGS=(--scope "$VERCEL_SCOPE")
fi

fail() {
  printf 'deploy: %s\n' "$1" >&2
  exit 1
}

require_var() {
  local name="$1"
  [[ -n "${!name:-}" ]] || fail "$name is required in .env"
}

set_env_value() {
  local name="$1" value="$2" tmp_file
  tmp_file="$(mktemp "${ENV_FILE}.XXXXXX")"
  if [[ -f "$ENV_FILE" ]]; then
    awk -v key="$name" -v replacement="$value" '
      BEGIN { prefix = key "="; found = 0 }
      index($0, prefix) == 1 { print prefix replacement; found = 1; next }
      { print }
      END { if (!found) print prefix replacement }
    ' "$ENV_FILE" >"$tmp_file"
  else
    printf '%s=%s\n' "$name" "$value" >"$tmp_file"
  fi
  mv "$tmp_file" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
}

ensure_relay_key() {
  if [[ -z "${WEATHER_RELAY_KEY:-}" ]]; then
    WEATHER_RELAY_KEY="$(openssl rand -hex 24)" || fail 'openssl could not generate WEATHER_RELAY_KEY'
    set_env_value WEATHER_RELAY_KEY "$WEATHER_RELAY_KEY"
    export WEATHER_RELAY_KEY
  fi
}

ensure_django_secret() {
  if [[ -z "${PROD_DJANGO_SECRET_KEY:-}" ]]; then
    PROD_DJANGO_SECRET_KEY="$(openssl rand -hex 32)" || fail 'openssl could not generate PROD_DJANGO_SECRET_KEY'
    set_env_value PROD_DJANGO_SECRET_KEY "$PROD_DJANGO_SECRET_KEY"
    export PROD_DJANGO_SECRET_KEY
  fi
}

run_wrangler() {
  (cd "$ROOT_DIR/relay" && npx wrangler@latest "$@")
}

run_vercel() {
  # The ${array[@]+...} form is needed on bash 3.2 (the macOS default), where
  # expanding an empty array under `set -u` is an "unbound variable" error.
  (cd "$ROOT_DIR" && npx vercel@latest "$@" ${VERCEL_SCOPE_ARGS[@]+"${VERCEL_SCOPE_ARGS[@]}"})
}

extract_workers_url() {
  printf '%s\n' "$1" | grep -Eo 'https://[A-Za-z0-9._-]+\.workers\.dev' | tail -n 1 || true
}

extract_project_domain() {
  local output="$1" project="$2"
  printf '%s\n' "$output" \
    | grep -Eo "${project}[A-Za-z0-9._-]*\\.vercel\\.app" \
    | head -n 1 | sed 's/[),.]$//' || true
}

run_relay() {
  ensure_relay_key
  require_var CLOUDFLARE_API_TOKEN
  require_var CLOUDFLARE_ACCOUNT_ID

  local deploy_output relay_url
  if ! deploy_output="$(run_wrangler deploy 2>&1)"; then
    printf '%s\n' "$deploy_output" >&2
    fail 'Cloudflare relay deployment failed'
  fi
  printf '%s\n' "$deploy_output"
  relay_url="$(extract_workers_url "$deploy_output")"
  [[ -n "$relay_url" ]] || fail 'could not find the workers.dev URL in Wrangler output'

  # Wrangler reads the value from stdin, so the shared key never appears in
  # the command line or deployment logs.
  if ! printf '%s\n' "$WEATHER_RELAY_KEY" | run_wrangler secret put RELAY_KEY >/dev/null; then
    fail 'Cloudflare relay secret upload failed'
  fi
  set_env_value RELAY_URL "$relay_url"
  RELAY_URL="$relay_url"
  export RELAY_URL
  printf 'Relay URL: %s\n' "$RELAY_URL"
}

add_vercel_project() {
  local project="$1" output
  if output="$(run_vercel project add "$project" 2>&1)"; then
    printf '%s\n' "$output"
    return
  fi
  if printf '%s\n' "$output" | grep -Eqi 'already exists|already been created|already added|project .* exists'; then
    printf '%s\n' "$output"
    return
  fi
  printf '%s\n' "$output" >&2
  fail "could not create Vercel project $project"
}

set_vercel_env() {
  local name="$1" value="$2"
  # The value goes in on stdin, never on the command line. --force overwrites
  # the value from an earlier deploy, which is what makes this safe to run again.
  if ! printf '%s' "$value" \
    | run_vercel env add "$name" --environment production --force --yes --cwd backend >/dev/null; then
    fail "could not set Vercel production variable $name"
  fi
}

# The stable production address a deploy was aliased to. The per-deployment
# address is no use to visitors: it sits behind Vercel's login.
extract_production_domain() {
  local output="$1" url
  url="$(printf '%s\n' "$output" \
    | grep -Eo '"productionUrl": *"https://[^"]+"' | grep -Eo 'https://[^"]+' | tail -n 1 || true)"
  if [[ -z "$url" ]]; then
    url="$(printf '%s\n' "$output" | grep 'Aliased' \
      | grep -Eo 'https://[A-Za-z0-9._-]+\.vercel\.app' | tail -n 1 || true)"
  fi
  printf '%s' "${url#https://}"
}

extract_deployment_url() {
  printf '%s\n' "$1" | grep -Eo 'https://[A-Za-z0-9._-]+\.vercel\.app' | tail -n 1 || true
}

# This project's health endpoint answers {"status": "ok", "time": "..."}.
# Checking for both fields stops the frontend from being pointed at an address
# that belongs to another project.
api_answers() {
  local api_domain="$1" body attempt
  # A new deployment can take a few seconds to answer, so try more than once.
  for attempt in 1 2 3 4; do
    body="$(curl -fsS --max-time 20 "https://$api_domain/api/health" 2>/dev/null || true)"
    if [[ "$body" == *'"status"'* && "$body" == *'"time"'* ]]; then
      return 0
    fi
    sleep 3
  done
  return 1
}

write_frontend_rewrite() {
  local api_domain="$1" config="$ROOT_DIR/frontend/vercel.json" status=0
  python3 - "$config" "$api_domain" <<'PY' || status=$?
import json
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
api_domain = sys.argv[2]
data = {}
if path.exists():
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError:
        # Status 3 tells the shell that the file is there and is not valid JSON.
        raise SystemExit(3)
data["rewrites"] = [{
    "source": "/api/:path*",
    "destination": f"https://{api_domain}/api/:path*",
}]
path.write_text(json.dumps(data, indent=2) + "\n")
PY
  # Writing a new file over one that cannot be read would drop its other
  # settings, such as the headers block.
  [[ "$status" -ne 3 ]] \
    || fail 'frontend/vercel.json is not valid JSON, so the /api rewrite was not written and the file is unchanged. Fix the file and deploy again.'
  [[ "$status" -eq 0 ]] || fail 'could not write the /api rewrite to frontend/vercel.json'
}

run_api() {
  ensure_django_secret
  require_var VERCEL_TOKEN
  require_var TOMTOM_API_KEY
  require_var RELAY_URL
  require_var WEATHER_RELAY_KEY

  add_vercel_project truck-weather-routing-api
  run_vercel link --yes --project truck-weather-routing-api --cwd backend >/dev/null
  set_vercel_env TOMTOM_API_KEY "$TOMTOM_API_KEY"
  set_vercel_env DJANGO_SECRET_KEY "$PROD_DJANGO_SECRET_KEY"
  set_vercel_env OPEN_METEO_BASE_URL "$RELAY_URL"
  set_vercel_env WEATHER_RELAY_KEY "$WEATHER_RELAY_KEY"
  set_vercel_env DJANGO_DEBUG false

  local deploy_output deployment_url inspect_output api_domain
  if ! deploy_output="$(run_vercel deploy --prod --yes --cwd backend 2>&1)"; then
    printf '%s\n' "$deploy_output" >&2
    fail 'Vercel API deployment failed'
  fi
  printf '%s\n' "$deploy_output"
  deployment_url="$(extract_deployment_url "$deploy_output")"
  [[ -n "$deployment_url" ]] || fail 'could not find the API deployment URL in Vercel output'

  api_domain="$(extract_production_domain "$deploy_output")"
  if [[ -z "$api_domain" ]]; then
    if ! inspect_output="$(run_vercel inspect "$deployment_url" --cwd backend 2>&1)"; then
      printf '%s\n' "$inspect_output" >&2
      fail 'could not inspect the API deployment'
    fi
    api_domain="$(extract_project_domain "$inspect_output" truck-weather-routing-api)"
  fi
  [[ -n "$api_domain" ]] || fail 'could not find the API production address in the Vercel output'
  api_answers "$api_domain" \
    || fail "https://$api_domain/api/health did not answer like this API. Either Vercel did not detect Django, or deployment protection is on for the project."
  API_DOMAIN="https://$api_domain"
  export API_DOMAIN
  write_frontend_rewrite "$api_domain"
  printf 'API URL: %s\n' "$API_DOMAIN"
}

read_api_domain_from_config() {
  local config="$ROOT_DIR/frontend/vercel.json"
  [[ -f "$config" ]] || return 0
  python3 - "$config" <<'PY'
import json
import pathlib
import sys
try:
    data = json.loads(pathlib.Path(sys.argv[1]).read_text())
except (OSError, json.JSONDecodeError):
    raise SystemExit(0)
for rewrite in data.get("rewrites", []):
    destination = rewrite.get("destination", "")
    host = destination.removeprefix("https://").split("/", 1)[0]
    if destination.startswith("https://"):
        print(host)
        break
PY
}

run_frontend() {
  require_var VERCEL_TOKEN
  add_vercel_project truck-weather-routing
  run_vercel link --yes --project truck-weather-routing --cwd frontend >/dev/null

  local api_domain="${API_DOMAIN:-}"
  if [[ -z "$api_domain" ]]; then
    api_domain="$(read_api_domain_from_config)"
  fi
  [[ -n "$api_domain" ]] || fail 'the API domain is missing. Deploy the API first.'
  api_domain="${api_domain#https://}"
  api_answers "$api_domain" \
    || fail "https://$api_domain/api/health did not answer like this API. Run ./scripts/deploy.sh api first."
  write_frontend_rewrite "$api_domain"

  local deploy_output deployment_url inspect_output app_domain
  if ! deploy_output="$(run_vercel deploy --prod --yes --cwd frontend 2>&1)"; then
    printf '%s\n' "$deploy_output" >&2
    fail 'Vercel frontend deployment failed'
  fi
  printf '%s\n' "$deploy_output"
  deployment_url="$(extract_deployment_url "$deploy_output")"
  [[ -n "$deployment_url" ]] || fail 'could not find the frontend deployment URL in Vercel output'
  app_domain="$(extract_production_domain "$deploy_output")"
  if [[ -z "$app_domain" ]]; then
    if ! inspect_output="$(run_vercel inspect "$deployment_url" --cwd frontend 2>&1)"; then
      printf '%s\n' "$inspect_output" >&2
      fail 'could not inspect the frontend deployment'
    fi
    app_domain="$(extract_project_domain "$inspect_output" truck-weather-routing)"
  fi
  [[ -n "$app_domain" ]] || fail 'could not find the frontend production address in the Vercel output'
  # The site is only working if its /api rewrite reaches this project's API.
  if ! api_answers "$app_domain"; then
    if curl -sI --max-time 20 "https://$app_domain/api/health" | grep -qi '^x-vercel-mitigated'; then
      # Vercel answers with a browser check when one address sends it many
      # requests in a short time. The deployment itself is not affected.
      fail "Vercel is showing its security checkpoint to this machine, so https://$app_domain could not be checked. Open it in a browser, or try again in a few minutes."
    fi
    fail "https://$app_domain/api/health did not answer. The rewrite in frontend/vercel.json is not reaching the API."
  fi
  printf 'App URL: https://%s\n' "$app_domain"
}

usage() {
  printf 'Usage: %s [relay|api|frontend|all]\n' "${BASH_SOURCE[0]}" >&2
}

TARGET="${1:-all}"
case "$TARGET" in
  relay) run_relay ;;
  api) run_api ;;
  frontend) run_frontend ;;
  all)
    run_relay
    run_api
    run_frontend
    ;;
  *) usage; exit 2 ;;
esac
