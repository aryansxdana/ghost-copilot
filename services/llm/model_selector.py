"""
MOD-06 — Model Selector

Detects available hardware and returns the best LLM configuration.

Usage:
    python model_selector.py           # prints JSON
    python model_selector.py --check   # prints human-readable summary
"""

import json
import subprocess
import sys


def detect_vram_gb() -> float:
    """Returns total VRAM in GB for the first NVIDIA GPU, or 0.0 if none."""
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=memory.total",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        # Output is in MiB — convert to GiB
        mb = float(out.strip().splitlines()[0])
        return mb / 1024.0
    except Exception:
        return 0.0


def detect_apple_silicon() -> bool:
    """Returns True if running on Apple Silicon (arm64 macOS)."""
    import platform
    return platform.system() == "Darwin" and platform.machine() == "arm64"


def select_model() -> dict:
    """
    Returns a dict with:
        model_id      — HuggingFace repo ID
        alias         — served model name (used in API requests as "model")
        quantization  — quantization scheme for vLLM
        backend       — "vllm" | "mlx"
        vram_gb       — detected VRAM (0 if no NVIDIA GPU)
        notes         — human-readable explanation
    """
    vram = detect_vram_gb()
    apple = detect_apple_silicon()

    if apple:
        return {
            "model_id": "mlx-community/Qwen3-8B-4bit",
            "alias": "qwen3-8b",
            "quantization": "4bit",
            "backend": "mlx",
            "vram_gb": 0.0,
            "notes": "Apple Silicon detected — use mlx-lm server (no Docker needed)",
            "start_cmd": (
                "pip install mlx-lm && "
                "mlx_lm.server --model mlx-community/Qwen3-8B-4bit --port 8001 --host 0.0.0.0"
            ),
        }

    if vram >= 8.0:
        return {
            "model_id": "Qwen/Qwen3-8B",
            "alias": "qwen3-8b",
            "quantization": "fp8",
            "backend": "vllm",
            "vram_gb": vram,
            "notes": f"NVIDIA GPU with {vram:.1f}GB VRAM — using Qwen3-8B fp8",
            "start_cmd": "python -m vllm.entrypoints.openai.api_server ...",
        }

    if vram >= 6.0:
        return {
            "model_id": "mistralai/Mistral-Small-3.1-24B-Instruct-2503",
            "alias": "mistral-small-3",
            "quantization": "awq",
            "backend": "vllm",
            "vram_gb": vram,
            "notes": f"NVIDIA GPU with {vram:.1f}GB VRAM — using Mistral-Small-3 AWQ",
            "start_cmd": "python -m vllm.entrypoints.openai.api_server ...",
        }

    if vram >= 4.0:
        return {
            "model_id": "microsoft/Phi-4-mini-instruct",
            "alias": "phi-4-mini",
            "quantization": "awq",
            "backend": "vllm",
            "vram_gb": vram,
            "notes": f"NVIDIA GPU with {vram:.1f}GB VRAM — using Phi-4-mini AWQ",
            "start_cmd": "python -m vllm.entrypoints.openai.api_server ...",
        }

    # CPU fallback
    return {
        "model_id": "microsoft/Phi-4-mini-instruct",
        "alias": "phi-4-mini",
        "quantization": "awq",
        "backend": "vllm-cpu",
        "vram_gb": 0.0,
        "notes": "No GPU detected — CPU mode will be slow (~5–30s TTFT). "
                 "Consider using a cloud API fallback (set OPENAI_API_KEY).",
        "start_cmd": (
            "python -m vllm.entrypoints.openai.api_server "
            "--model microsoft/Phi-4-mini-instruct --port 8001 --device cpu"
        ),
    }


if __name__ == "__main__":
    cfg = select_model()
    if "--check" in sys.argv:
        print("=" * 50)
        print("GhostCopilot LLM Model Selector")
        print("=" * 50)
        for k, v in cfg.items():
            print(f"  {k:<14}: {v}")
    else:
        print(json.dumps(cfg, indent=2))
