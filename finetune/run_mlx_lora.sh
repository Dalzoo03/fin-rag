#!/usr/bin/env bash
# v2 LoRA 학습 및 OpenAI 호환 로컬 서빙 (Apple Silicon, Python 3.12 .venv-mlx)
# 사용: bash finetune/run_mlx_lora.sh [setup|data|train|fuse|serve|all]
set -euo pipefail
cd "$(dirname "$0")/.."

MODEL="${MODEL:-mlx-community/Qwen2.5-3B-Instruct-4bit}"
DATA_DIR="${DATA_DIR:-finetune/data}"
ADAPTER_DIR="${ADAPTER_DIR:-finetune/adapters}"
FUSED_DIR="${FUSED_DIR:-finetune/fused}"
ITERS="${ITERS:-300}"
PORT="${PORT:-8080}"
VENV=".venv-mlx"

setup() {
  python3.12 -m venv "$VENV"
  "$VENV/bin/pip" install -U mlx-lm
}
data()  { .venv/bin/python -m finetune.build_dataset --out-dir "$DATA_DIR"; }
train() {
  "$VENV/bin/mlx_lm.lora" --model "$MODEL" --train --data "$DATA_DIR" \
    --adapter-path "$ADAPTER_DIR" --iters "$ITERS" --batch-size 2 --num-layers 16 \
    --learning-rate 1e-5 --mask-prompt
}
fuse()  { "$VENV/bin/mlx_lm.fuse" --model "$MODEL" --adapter-path "$ADAPTER_DIR" --save-path "$FUSED_DIR"; }
serve() {
  # 앱 연동: OPENAI_BASE_URL=http://127.0.0.1:$PORT/v1 OPENAI_MODEL=$MODEL
  "$VENV/bin/mlx_lm.server" --model "$MODEL" --adapter-path "$ADAPTER_DIR" --host 127.0.0.1 --port "$PORT"
}

case "${1:-all}" in
  setup|data|train|fuse|serve) "$1" ;;
  all) data; train; serve ;;
  *) echo "usage: $0 [setup|data|train|fuse|serve|all]" >&2; exit 1 ;;
esac
