#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_DIR="${ROOT_DIR}/app"
BACKEND_DIR="${APP_DIR}/backend"
FRONTEND_DIR="${APP_DIR}/frontend"
LOG_DIR="${ROOT_DIR}/.local/visualization-logs"
ENV_FILE="${APP_DIR}/.env"
DEMO_ROOT="${ROOT_DIR}/demo"
DEMO_RUNTIME_ROOT="${ROOT_DIR}/tj-house-runtime"

BACKEND_HOST="${BACKEND_HOST:-}"
BACKEND_PORT="${BACKEND_PORT:-}"
FRONTEND_HOST="${FRONTEND_HOST:-}"
FRONTEND_PORT="${FRONTEND_PORT:-}"
HTTP_PORT="${TJ_HOUSE_HTTP_PORT:-}"
BACKEND_RELOAD="${BACKEND_RELOAD:-}"

log() {
  printf '[run_app] %s\n' "$*"
}

fail() {
  log "$*" >&2
  exit 1
}

usage() {
  refresh_runtime_settings
  cat <<EOF
Usage:
  $(basename "$0") demo

Modes:
  demo    Run the checked-in public demo on the host.

Optional environment variables:
  BACKEND_HOST      Local backend bind host for demo mode. Default: ${BACKEND_HOST}
  BACKEND_PORT      Backend port for demo mode. Default: ${BACKEND_PORT}
  FRONTEND_HOST     Local frontend bind host for demo mode. Default: ${FRONTEND_HOST}
  FRONTEND_PORT     Frontend port for demo mode. Default: ${FRONTEND_PORT}
  DEV_API_BASE_URL  Frontend API base URL. Default: auto-detect host IP, fallback 127.0.0.1
  BACKEND_RELOAD    Enable backend hot reload. Default: ${BACKEND_RELOAD}

Examples:
  ./scripts/run-app.sh demo
  DEV_API_BASE_URL=http://192.168.1.23:${BACKEND_PORT} ./scripts/run-app.sh demo
EOF
}

require_cmd() {
  local cmd="$1"
  command -v "${cmd}" >/dev/null 2>&1 || fail "missing required command: ${cmd}"
}

read_env_value() {
  local env_file="$1"
  local key="$2"

  [[ -f "${env_file}" ]] || return 0

  awk -F= -v key="${key}" '
    $1 == key {
      sub(/^[[:space:]]+/, "", $2)
      sub(/[[:space:]]+$/, "", $2)
      print $2
      exit
    }
  ' "${env_file}"
}

load_env_exports() {
  local env_file="$1"

  [[ -f "${env_file}" ]] || return 0

  while IFS= read -r raw_line || [[ -n "${raw_line}" ]]; do
    local line="${raw_line}"
    line="${line#"${line%%[![:space:]]*}"}"
    line="${line%"${line##*[![:space:]]}"}"

    [[ -z "${line}" ]] && continue
    [[ "${line}" == \#* ]] && continue

    if [[ "${line}" == export\ * ]]; then
      line="${line#export }"
      line="${line#"${line%%[![:space:]]*}"}"
    fi

    [[ -z "${line}" ]] && continue
    [[ "${line}" == \#* ]] && continue
    [[ "${line}" != *"="* ]] && continue

    local key="${line%%=*}"
    local value="${line#*=}"
    key="${key#"${key%%[![:space:]]*}"}"
    key="${key%"${key##*[![:space:]]}"}"

    if [[ ! "${key}" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
      continue
    fi

    if [[ -n "${!key:-}" ]]; then
      continue
    fi

    value="${value#"${value%%[![:space:]]*}"}"
    value="${value%"${value##*[![:space:]]}"}"

    if [[ "${value}" == \"* || "${value}" == \'* ]]; then
      if [[ ( "${value}" == \"*\" && "${value}" == *\" ) || ( "${value}" == \'*\' && "${value}" == *\' ) ]]; then
        value="${value:1:${#value}-2}"
      fi
    else
      if [[ "${value}" =~ ^(.*[^[:space:]])[[:space:]]+#.*$ ]]; then
        value="${BASH_REMATCH[1]}"
        value="${value%"${value##*[![:space:]]}"}"
      fi
    fi

    export "${key}=${value}"
  done <"${env_file}"
}

load_default_env_if_present() {
  if [[ -f "${ENV_FILE}" ]]; then
    log "loading env exports from ${ENV_FILE}"
    load_env_exports "${ENV_FILE}"
  fi
}

refresh_runtime_settings() {
  BACKEND_HOST="${BACKEND_HOST:-0.0.0.0}"
  BACKEND_PORT="${BACKEND_PORT:-${TJ_HOUSE_BACKEND_PORT:-8010}}"
  FRONTEND_HOST="${FRONTEND_HOST:-0.0.0.0}"
  FRONTEND_PORT="${FRONTEND_PORT:-5173}"
  HTTP_PORT="${HTTP_PORT:-${TJ_HOUSE_HTTP_PORT:-8080}}"
  BACKEND_RELOAD="${BACKEND_RELOAD:-1}"
}

configure_demo_runtime_paths() {
  export TJ_HOUSE_BACKEND_DB_PATH="${DEMO_RUNTIME_ROOT}/state/sqlite/visualization.db"
  export TJ_HOUSE_BACKEND_MEDIA_ROOT="${DEMO_RUNTIME_ROOT}/state/media"
  export TJ_HOUSE_BACKEND_DEMO_JSON_PATH="${DEMO_ROOT}/projects.json"
  export TJ_HOUSE_BACKEND_BOUNDARY_JSON_PATH="${DEMO_ROOT}/project-boundaries.json"
  export TJ_HOUSE_BACKEND_BOUNDARY_ALIAS_JSON_PATH=""
  export TJ_HOUSE_BACKEND_POINT_OVERRIDE_JSON_PATH=""
  export TJ_HOUSE_BACKEND_POINT_CANDIDATE_JSON_PATH="${DEMO_ROOT}/project-point-candidates.json"
  export TJ_HOUSE_BACKEND_BUILDING_SALES_JSON_PATH="${DEMO_ROOT}/project-building-sales.json"
  export TJ_HOUSE_BACKEND_FLOORPLAN_ENRICHMENT_JSON_PATH="${DEMO_ROOT}/project-floorplan-enrichment.json"
  export TJ_HOUSE_BACKEND_TRANSIT_SUMMARY_JSON_PATH="${DEMO_ROOT}/project-transit-summaries.json"
  export TJ_HOUSE_BACKEND_ENABLE_RUNTIME_COMPANION_SYNC=1

  mkdir -p "$(dirname "${TJ_HOUSE_BACKEND_DB_PATH}")"
  mkdir -p "${TJ_HOUSE_BACKEND_MEDIA_ROOT}"
}

bootstrap_demo_runtime_if_missing() {
  if [[ -f "${TJ_HOUSE_BACKEND_DB_PATH}" ]]; then
    return 0
  fi

  log "bootstrapping demo runtime from checked-in demo bundle"
  (
    cd "${BACKEND_DIR}"
    source .venv/bin/activate
    exec house-workbench-backend import-demo
  )
}

# Backward-compatible sourced helpers for existing local tests/scripts.
bootstrap_local_runtime_if_missing() {
  bootstrap_demo_runtime_if_missing
}

detect_primary_ip() {
  local routed_ip=""
  routed_ip="$(ip route get 1.1.1.1 2>/dev/null | awk '/src/ {for (i = 1; i <= NF; i++) if ($i == "src") {print $(i + 1); exit}}')"
  if [[ -n "${routed_ip}" ]]; then
    printf '%s\n' "${routed_ip}"
    return
  fi

  hostname -I 2>/dev/null | tr ' ' '\n' | awk '
    $0 !~ /^127\./ && $0 !~ /^169\.254\./ && $0 != "" { print; exit }
  '
}

resolve_dev_api_base_url() {
  if [[ -n "${DEV_API_BASE_URL:-}" ]]; then
    printf '%s\n' "${DEV_API_BASE_URL}"
    return
  fi

  local primary_ip
  primary_ip="$(detect_primary_ip)"
  if [[ -n "${primary_ip}" ]]; then
    printf 'http://%s:%s\n' "${primary_ip}" "${BACKEND_PORT}"
    return
  fi

  printf 'http://127.0.0.1:%s\n' "${BACKEND_PORT}"
}

append_unique_csv_value() {
  local value="$1"
  shift || true
  local existing

  [[ -n "${value}" ]] || return 0

  for existing in "$@"; do
    [[ "${existing}" == "${value}" ]] && return 0
  done

  printf '%s\n' "${value}"
}

resolve_dev_cors_origins() {
  local primary_ip="${1:-}"
  local configured="${TJ_HOUSE_BACKEND_CORS_ORIGINS:-}"
  local candidate=""
  local -a origins=()
  local -a configured_items=()

  if [[ -n "${configured}" ]]; then
    IFS=',' read -r -a configured_items <<< "${configured}"
    for candidate in "${configured_items[@]}"; do
      candidate="${candidate#"${candidate%%[![:space:]]*}"}"
      candidate="${candidate%"${candidate##*[![:space:]]}"}"
      if [[ -n "${candidate}" ]]; then
        origins+=("${candidate}")
      fi
    done
  fi

  while IFS= read -r candidate; do
    origins+=("${candidate}")
  done < <(
    append_unique_csv_value "http://127.0.0.1:${FRONTEND_PORT}" "${origins[@]}"
    append_unique_csv_value "http://localhost:${FRONTEND_PORT}" "${origins[@]}"
    if [[ -n "${primary_ip}" ]]; then
      append_unique_csv_value "http://${primary_ip}:${FRONTEND_PORT}" "${origins[@]}"
    fi
    if [[ -n "${FRONTEND_HOST}" && "${FRONTEND_HOST}" != "0.0.0.0" && "${FRONTEND_HOST}" != "::" ]]; then
      append_unique_csv_value "http://${FRONTEND_HOST}:${FRONTEND_PORT}" "${origins[@]}"
    fi
  )

  local joined=""
  local origin=""
  for origin in "${origins[@]}"; do
    if [[ -z "${joined}" ]]; then
      joined="${origin}"
    else
      joined="${joined},${origin}"
    fi
  done

  printf '%s\n' "${joined}"
}

collect_listener_pids() {
  local port="$1"

  if command -v lsof >/dev/null 2>&1; then
    lsof -tiTCP:"${port}" -sTCP:LISTEN 2>/dev/null || true
    return
  fi

  if command -v fuser >/dev/null 2>&1; then
    fuser -n tcp "${port}" 2>/dev/null | tr ' ' '\n' | sed '/^$/d' || true
    return
  fi

  ss -ltnp "( sport = :${port} )" 2>/dev/null | grep -o 'pid=[0-9]\+' | cut -d= -f2 | sort -u || true
}

kill_listener_port() {
  local port="$1"
  local survivors=()
  mapfile -t pids < <(collect_listener_pids "${port}")

  if ((${#pids[@]} == 0)); then
    return
  fi

  log "stopping listeners on tcp/${port}: ${pids[*]}"
  kill "${pids[@]}" 2>/dev/null || true
  sleep 1

  for pid in "${pids[@]}"; do
    if kill -0 "${pid}" 2>/dev/null; then
      survivors+=("${pid}")
    fi
  done

  if ((${#survivors[@]} > 0)); then
    log "force killing listeners on tcp/${port}: ${survivors[*]}"
    kill -9 "${survivors[@]}" 2>/dev/null || true
  fi
}

stop_local_dev() {
  kill_listener_port "${BACKEND_PORT}"
  kill_listener_port "${FRONTEND_PORT}"
}

stop_compose() {
  if ! command -v docker >/dev/null 2>&1; then
    return
  fi

  if ! docker compose version >/dev/null 2>&1; then
    return
  fi

  log "stopping compose stack"
  (
    cd "${APP_DIR}"
    docker compose down --remove-orphans >/dev/null 2>&1 || true
  )
}

clean_existing_services() {
  stop_local_dev
  stop_compose
}

wait_for_http_200() {
  local url="$1"
  local label="$2"
  local timeout_seconds="${3:-30}"
  local second

  for ((second = 1; second <= timeout_seconds; second++)); do
    if curl --silent --fail "${url}" >/dev/null; then
      log "${label} is ready: ${url}"
      return 0
    fi
    sleep 1
  done

  return 1
}

wait_for_http_response() {
  local url="$1"
  local label="$2"
  local timeout_seconds="${3:-30}"
  local second

  for ((second = 1; second <= timeout_seconds; second++)); do
    if curl --silent --output /dev/null "${url}"; then
      log "${label} is responding: ${url}"
      return 0
    fi
    sleep 1
  done

  return 1
}

ensure_dev_prereqs() {
  [[ -d "${BACKEND_DIR}/.venv" ]] || fail "missing backend virtualenv: ${BACKEND_DIR}/.venv"
  [[ -d "${FRONTEND_DIR}/node_modules" ]] || fail "missing frontend dependencies: ${FRONTEND_DIR}/node_modules"
}

start_host_dev_runtime() {
  local mode_label="$1"

  require_cmd curl
  require_cmd npm
  ensure_dev_prereqs
  clean_existing_services
  mkdir -p "${LOG_DIR}"

  local backend_log="${LOG_DIR}/backend.log"
  local frontend_log="${LOG_DIR}/frontend.log"
  local dev_api_base_url
  local primary_ip
  local backend_pid=""
  local frontend_pid=""
  local tail_pid=""

  dev_api_base_url="$(resolve_dev_api_base_url)"
  primary_ip="$(detect_primary_ip)"
  export TJ_HOUSE_BACKEND_CORS_ORIGINS
  TJ_HOUSE_BACKEND_CORS_ORIGINS="$(resolve_dev_cors_origins "${primary_ip}")"

  : >"${backend_log}"
  : >"${frontend_log}"

  cleanup() {
    local exit_code="$?"
    trap - EXIT INT TERM

    for pid in "${tail_pid}" "${frontend_pid}" "${backend_pid}"; do
      if [[ -n "${pid}" ]] && kill -0 "${pid}" 2>/dev/null; then
        kill "${pid}" 2>/dev/null || true
      fi
    done

    wait "${tail_pid}" 2>/dev/null || true
    wait "${frontend_pid}" 2>/dev/null || true
    wait "${backend_pid}" 2>/dev/null || true
    exit "${exit_code}"
  }
  trap cleanup EXIT INT TERM

  log "starting backend on ${BACKEND_HOST}:${BACKEND_PORT}"
  (
    cd "${BACKEND_DIR}"
    source .venv/bin/activate
    backend_args=(serve --host "${BACKEND_HOST}" --port "${BACKEND_PORT}")
    if [[ "${BACKEND_RELOAD}" == "1" ]]; then
      backend_args+=(--reload)
    fi
    exec house-workbench-backend "${backend_args[@]}"
  ) >"${backend_log}" 2>&1 &
  backend_pid="$!"

  if ! wait_for_http_200 "http://127.0.0.1:${BACKEND_PORT}/health" "backend" 30; then
    fail "backend failed to become ready; see ${backend_log}"
  fi

  log "starting frontend on ${FRONTEND_HOST}:${FRONTEND_PORT}"
  (
    cd "${FRONTEND_DIR}"
    export VITE_API_BASE_URL="${dev_api_base_url}"
    exec npm run dev -- --host "${FRONTEND_HOST}" --port "${FRONTEND_PORT}"
  ) >"${frontend_log}" 2>&1 &
  frontend_pid="$!"

  if ! wait_for_http_response "http://127.0.0.1:${FRONTEND_PORT}" "frontend" 30; then
    fail "frontend failed to become ready; see ${frontend_log}"
  fi

  log "${mode_label} ready"
  log "frontend: http://127.0.0.1:${FRONTEND_PORT}/"
  if [[ -n "${primary_ip}" ]]; then
    log "frontend (LAN): http://${primary_ip}:${FRONTEND_PORT}/"
  fi
  log "backend health: http://127.0.0.1:${BACKEND_PORT}/health"
  log "frontend API base: ${dev_api_base_url}"
  log "backend CORS origins: ${TJ_HOUSE_BACKEND_CORS_ORIGINS}"
  log "backend hot reload: ${BACKEND_RELOAD}"
  if [[ -n "${TJ_HOUSE_BACKEND_DB_PATH:-}" ]]; then
    log "backend DB path: ${TJ_HOUSE_BACKEND_DB_PATH}"
  fi
  if [[ -n "${TJ_HOUSE_BACKEND_MEDIA_ROOT:-}" ]]; then
    log "backend media root: ${TJ_HOUSE_BACKEND_MEDIA_ROOT}"
  fi
  log "logs: ${backend_log} ${frontend_log}"
  log "press Ctrl-C to stop both processes"

  tail -n 20 -F "${backend_log}" "${frontend_log}" &
  tail_pid="$!"

  wait -n "${backend_pid}" "${frontend_pid}"
}

start_demo() {
  load_default_env_if_present
  refresh_runtime_settings
  configure_demo_runtime_paths
  bootstrap_demo_runtime_if_missing
  start_host_dev_runtime "demo mode"
}

main() {
  local mode="${1:-}"

  case "${mode}" in
    demo)
      start_demo
      ;;
    -h|--help|help|"")
      usage
      ;;
    *)
      fail "unknown mode: ${mode}"
      ;;
  esac
}

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
  main "$@"
fi
