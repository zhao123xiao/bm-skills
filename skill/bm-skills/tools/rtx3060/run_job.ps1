param([ValidateSet('smoke','observe')][string]$Mode='smoke',[ValidatePattern('^[a-z0-9_-]{1,48}$')][string]$Job='solo',[string]$PortableRoot='')
$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new(); $env:PYTHONUTF8='1'; $env:PYTHONDONTWRITEBYTECODE='1'
if ($PortableRoot -eq '') {$PortableRoot=$env:COMFY_PORTABLE_ROOT}
if (-not $PortableRoot -or -not (Test-Path (Join-Path $PortableRoot 'python_embeded\python.exe'))){$PortableRoot=Read-Host 'Paste local NVIDIA ComfyUI Windows portable root (contains python_embeded and ComfyUI)'}
if (-not $PortableRoot){throw 'Official ComfyUI Windows portable for NVIDIA is required. See START_HERE.'}
$PortableRoot=$PortableRoot.Trim().Trim('"'); $py=Join-Path $PortableRoot 'python_embeded\python.exe';$comfy=Join-Path $PortableRoot 'ComfyUI';if (-not (Test-Path $py) -or -not (Test-Path (Join-Path $comfy 'main.py'))){throw 'Wrong ComfyUI portable root; no changes were made.'}
& $py -s -B (Join-Path $PSScriptRoot 'worker.py') run --root $PSScriptRoot --comfy $comfy --job $Job --mode $Mode;exit $LASTEXITCODE
