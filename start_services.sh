#!/bin/bash

# Start Dummy Stock API and Streamlit App

cd /Users/rithvik/projects/ai-agent-ollama
source ai-agent/bin/activate

echo "Starting Dummy Stock API..."
python dummy_stock_api.py &
API_PID=$!

echo "Waiting for API to start..."
sleep 3

echo "Starting Streamlit App..."
streamlit run streamlit_ollama_agent.py &
STREAMLIT_PID=$!

echo ""
echo "✅ Both services started!"
echo "  - Dummy Stock API: http://localhost:5000 (PID: $API_PID)"
echo "  - Streamlit App: http://localhost:8501 (PID: $STREAMLIT_PID)"
echo ""
echo "Press Ctrl+C to stop both services"

# Wait for user interrupt
trap "kill $API_PID $STREAMLIT_PID 2>/dev/null; exit" INT TERM
wait

