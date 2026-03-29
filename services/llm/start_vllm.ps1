# start_vllm.ps1 — Start vLLM inference server on Windows (PowerShell)
# Requires: NVIDIA GPU, CUDA 12.1+, vLLM installed in current Python env

$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$cfgJson = python "$scriptDir\model_selector.py"
$cfg = $cfgJson | ConvertFrom-Json

Write-Host "==> $($cfg.notes)"

if ($cfg.backend -eq "mlx") {
    Write-Host "==> Apple Silicon — use mlx_lm.server, not this script."
    exit 0
}

Write-Host "==> Starting vLLM: model=$($cfg.model_id)  alias=$($cfg.alias)  quant=$($cfg.quantization)"

python -m vllm.entrypoints.openai.api_server `
    --model               $cfg.model_id `
    --served-model-name   $cfg.alias `
    --quantization        $cfg.quantization `
    --port                8001 `
    --host                0.0.0.0 `
    --max-model-len       32768 `
    --gpu-memory-utilization 0.90 `
    --enable-prefix-caching `
    --disable-log-requests
