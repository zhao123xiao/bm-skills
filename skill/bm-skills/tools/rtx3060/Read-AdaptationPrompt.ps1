[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$gpuNames = @()
$nvidiaSmi = Get-Command nvidia-smi.exe, nvidia-smi -ErrorAction SilentlyContinue | Select-Object -First 1
if ($nvidiaSmi) {
    $raw = & $nvidiaSmi.Source --query-gpu=name --format=csv,noheader 2>$null
    if ($LASTEXITCODE -eq 0) { $gpuNames = @($raw | Where-Object { $_ -and $_.Trim() }) }
}
if ($gpuNames.Count -eq 0) {
    $gpuNames = @(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | ForEach-Object Name | Where-Object { $_ })
}
$gpuNames = @($gpuNames | ForEach-Object { $_.Trim() } | Select-Object -Unique)
Write-Output ('Detected display adapters: ' + ($gpuNames -join '; '))
$is3060 = @($gpuNames | Where-Object { $_ -match '(?i)(NVIDIA\s+)?(GeForce\s+)?RTX\s+3060(\s+Laptop\s+GPU)?$' }).Count -gt 0
if (-not $is3060) {
    Write-Output 'RTX 3060 was not confirmed; the 3060-specific prompt was not loaded. Continue with the general bm-skills workflow and actual hardware evidence.'
    exit 3
}
$prompt = Join-Path $PSScriptRoot 'PROMPT_3060_SELF_ADAPTATION.md'
if (-not (Test-Path -LiteralPath $prompt -PathType Leaf)) { throw 'The bundled RTX 3060 adaptation prompt is missing.' }
Write-Output 'Confirmed RTX 3060. Load the following project prompt:'
Get-Content -LiteralPath $prompt -Raw -Encoding UTF8
