#!/bin/bash
# Run AI Companions

cd "$(dirname "$0")"

# Activate virtual environment
if [ -d "venv" ]; then
    source venv/bin/activate
else
    echo "❌ Virtual environment not found!"
    echo "   Run ./install.sh first"
    exit 1
fi

# Check if LM Studio or Ollama is running
echo "🔍 Checking for LLM backend..."
if curl -s http://localhost:1234/v1/models > /dev/null 2>&1; then
    echo "✅ LM Studio detected"
elif curl -s http://localhost:11434/v1/models > /dev/null 2>&1; then
    echo "✅ Ollama detected"
else
    echo "⚠️  No LLM detected - start LM Studio or Ollama first"
fi

echo ""
echo "🚀 Starting AI Companions..."
echo "   Open http://localhost:8501 in your browser"
echo ""

streamlit run app.py --server.port 8501
