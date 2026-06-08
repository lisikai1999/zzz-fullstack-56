#!/bin/bash
# Start the backend and frontend dev servers

echo "=== Data Masking & Synthetic Platform ==="
echo ""

# Generate demo data if not exists
if [ ! -f backend/demo_data.db ]; then
    echo "Generating demo data..."
    cd backend && python seed_demo.py && cd ..
fi

# Start backend
echo "Starting backend on http://localhost:8000 ..."
cd backend && uvicorn app.main:app --reload --port 8000 &
BACKEND_PID=$!

# Start frontend
echo "Starting frontend on http://localhost:3000 ..."
cd frontend && npm run dev &
FRONTEND_PID=$!

echo ""
echo "Backend PID: $BACKEND_PID"
echo "Frontend PID: $FRONTEND_PID"
echo "Press Ctrl+C to stop both"

trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null" EXIT
wait
