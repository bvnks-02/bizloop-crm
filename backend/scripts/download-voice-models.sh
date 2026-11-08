#!/bin/sh
# Downloads the local voice models into ./models (about 1.3 GB in total).
#  - whisper base.en (English speech recognition, MIT)               ~148 MB
#  - Qwen2.5-1.5B-Instruct Q4_K_M (text → form fields, Apache-2.0)    ~1.1 GB
# Swap in a larger model by setting LLM_MODEL_FILE in .env.
set -e
cd "$(dirname "$0")/.."
mkdir -p models
fetch() {
  if [ -s "models/$2" ]; then echo "✓ models/$2 already present"; return; fi
  echo "↓ $2"
  # -C - resumes an interrupted download
  curl -fL --retry 5 --retry-delay 5 -C - -o "models/$2.part" "$1" && mv "models/$2.part" "models/$2"
}
fetch "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin" "ggml-base.en.bin"
fetch "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf" "qwen2.5-1.5b-instruct-q4_k_m.gguf"
echo "Done. Start with: docker compose -f docker-compose.prod.yml --profile voice up -d"
