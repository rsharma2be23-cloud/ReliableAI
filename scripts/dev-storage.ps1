# Dot-source in the current Windows terminal. No persistent environment changes.
$env:TEMP = 'E:\Temp'
$env:TMP = $env:TEMP
$cacheRoot = 'E:\ReliableAI-cache'
$env:XDG_CACHE_HOME = $cacheRoot
$env:PYTHONPYCACHEPREFIX = "$cacheRoot\pycache"
$env:PIP_CACHE_DIR = "$cacheRoot\pip"
$env:UV_CACHE_DIR = "$cacheRoot\uv"
$env:npm_config_cache = "$cacheRoot\npm"
$env:npm_config_store_dir = "$cacheRoot\pnpm-store"
$env:PNPM_HOME = "$cacheRoot\pnpm"
$env:HF_HOME = "$cacheRoot\huggingface"
$env:HF_HUB_CACHE = "$env:HF_HOME\hub"
$env:TORCH_HOME = "$cacheRoot\torch"
$env:PLAYWRIGHT_BROWSERS_PATH = "$cacheRoot\playwright"
$env:RUFF_CACHE_DIR = "$cacheRoot\ruff"
New-Item -ItemType Directory -Force -Path $env:TEMP,$cacheRoot | Out-Null
