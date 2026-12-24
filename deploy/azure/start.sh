#!/usr/bin/env bash
set -euo pipefail

# Biến môi trường mặc định an toàn cho Production trên Azure Container Apps
export ENVIRONMENT="${ENVIRONMENT:-production}"
export ENV="${ENV:-production}"
export REQUIRE_USER_API_KEY="${REQUIRE_USER_API_KEY:-false}"
export GEMINI_MODEL_NAME="${GEMINI_MODEL_NAME:-gemini-3.5-flash-lite}"
export GEMINI_BASE_URL="${GEMINI_BASE_URL:-https://generativelanguage.googleapis.com/v1beta/openai/}"
export SEARCH_ROOM_API_BASE="${SEARCH_ROOM_API_BASE:-http://127.0.0.1:8000/api/v1}"
export CORS_ORIGINS="${CORS_ORIGINS:-[\"https://homigo-frontend-iota.vercel.app\"]}"
export CORS_ALLOWED_ORIGINS="${CORS_ALLOWED_ORIGINS:-https://homigo-frontend-iota.vercel.app}"
export MODELS_CACHE_DIR="${MODELS_CACHE_DIR:-/app/models_cache}"
export HF_HOME="${HF_HOME:-/app/models_cache}"
export HOST="127.0.0.1"

mkdir -p /app/ai-agent/data /app/ai-agent/traces /app/backend/data
mkdir -p /tmp/nginx_client_body /tmp/nginx_proxy /tmp/nginx_fastcgi /tmp/nginx_uwsgi /tmp/nginx_scgi

cleanup() {
    echo "[start.sh] Shutting down child processes..."
    kill "${BACKEND_PID:-}" "${AGENT_PID:-}" "${NGINX_PID:-}" 2>/dev/null || true
    wait "${BACKEND_PID:-}" "${AGENT_PID:-}" "${NGINX_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT SIGTERM SIGINT

echo "[start.sh] Starting backend on 127.0.0.1:8000..."
(
    cd /app/backend
    exec /opt/venv-backend/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --log-level info
) &
BACKEND_PID=$!

echo "[start.sh] Starting ai-agent on 127.0.0.1:8001..."
(
    cd /app/ai-agent
    exec /opt/venv-agent/bin/uvicorn main:app --host 127.0.0.1 --port 8001 --workers 1 --log-level info
) &
AGENT_PID=$!

# Đợi cả 2 dịch vụ nội bộ trả 200 trước khi mở Nginx cổng 7860
# để request cold-start đầu tiên (min-replicas=0) chờ mượt và nhận 200 OK thay vì 502.
wait_for_service() {
    local name="$1"
    local url="$2"
    local retries=90
    for i in $(seq 1 "$retries"); do
        if curl -fsS "$url" >/dev/null 2>&1; then
            echo "[start.sh] ${name} is ready (${url})."
            return 0
        fi
        sleep 1
    done
    echo "[start.sh] ERROR: ${name} did not respond within ${retries}s (${url})."
    return 1
}

wait_for_service "backend" "http://127.0.0.1:8000/api/v1/health"
wait_for_service "ai-agent" "http://127.0.0.1:8001/api/v1/health"

echo "[start.sh] Starting nginx gateway on port 7860..."
nginx -c /app/nginx.conf -g "daemon off;" &
NGINX_PID=$!

# Dừng container sạch nếu bất kỳ tiến trình con nào thoát để Azure tự khởi động lại
wait -n "$BACKEND_PID" "$AGENT_PID" "$NGINX_PID"
EXIT_CODE=$?
echo "[start.sh] A child process exited with code ${EXIT_CODE}."
exit "$EXIT_CODE"
