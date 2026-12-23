#!/bin/bash
# Install Ollama and pull Nous Hermes models for LuminaOS AI Assistant
set -euo pipefail

echo "==> Installing Ollama for local AI inference..."

# Check if already installed
if command -v ollama &> /dev/null; then
    echo "Ollama is already installed"
else
    # Install Ollama
    curl -fsSL https://ollama.ai/install.sh | bash
fi

echo "==> Pulling Nous Hermes models..."

# Pull recommended models
MODELS=(
    "nous-hermes-2:7b"
    "qwen2.5:7b"
    "llama3.2:3b"
)

for model in "${MODELS[@]}"; do
    if ollama list | grep -q "^${model%%:*}"; then
        echo "Model ${model} already installed"
    else
        echo "Pulling ${model}..."
        ollama pull "${model}" || echo "Warning: Failed to pull ${model}"
    fi
done

echo "==> Enabling AI service..."

# Enable and start the AI service
systemctl enable lumina-ai-service 2>/dev/null || true
systemctl start lumina-ai-service 2>/dev/null || true

echo ""
echo "✅ AI Assistant setup complete!"
echo ""
echo "To use the AI Assistant:"
echo "  1. Open AI Assistant from the app launcher"
echo "  2. Select a model from the dropdown"
echo "  3. Start chatting or use quick actions"
echo ""
echo "To manage models:"
echo "  ollama list          # Show installed models"
echo "  ollama pull <model>  # Download a new model"
echo "  ollama rm <model>    # Remove a model"
echo ""
