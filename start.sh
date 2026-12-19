#!/bin/bash
set -e
cd "$(dirname "$0")"

echo "Chakravyuh - startup"

if [ ! -d "venv" ]; then
  echo "Creating virtual environment..."
  python3 -m venv venv
fi
source venv/bin/activate

echo "Installing backend dependencies..."
pip install -q -r requirements.txt

if [ ! -f "data/transactions.db" ]; then
  echo "No dataset found - generating one..."
  python3 -c "
from fastapi.testclient import TestClient
from mock_api.app import app
c = TestClient(app)
print(c.post('/simulate', params={'num_days':14,'normal_txns_per_day':400,'mode':'mule'}).json())
"
fi

if [ ! -d "dashboard/node_modules" ]; then
  echo "Installing frontend dependencies..."
  (cd dashboard && npm install)
fi

cleanup() {
  echo ""
  echo "Stopping..."
  kill "$API_PID" "$WEB_PID" 2>/dev/null || true
  wait "$API_PID" "$WEB_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

API_PORT="${API_PORT:-8000}"
WEB_PORT="${WEB_PORT:-5173}"
export VITE_API_URL="${VITE_API_URL:-http://localhost:$API_PORT}"

echo ""
echo "Starting API on http://localhost:$API_PORT"
PYTHONPATH=. uvicorn mock_api.app:app --host 0.0.0.0 --port "$API_PORT" &
API_PID=$!

echo "Starting dashboard on http://localhost:$WEB_PORT"
(cd dashboard && npm run dev -- --port "$WEB_PORT" --strictPort) &
WEB_PID=$!

echo ""
echo "Chakravyuh is running. Press Ctrl+C to stop."
echo ""
wait "$API_PID" "$WEB_PID"
