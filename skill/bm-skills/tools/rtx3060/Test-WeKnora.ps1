[CmdletBinding()]
param(
    [ValidateSet('prepare','check','first','full')][string]$Phase = 'check',
    [string]$Root = (Join-Path $HOME 'bm28-test'),
    [string]$Python = 'py.exe'
)
$ErrorActionPreference = 'Stop'
# Resolve only the named user variables when Codex inherited a stale process environment.
$names = @('MODE','BASE_URL','API_KEY','EMBED_MODEL_ID','LABEL_URL','LABEL_MODEL_PREFIX','LABEL_MODEL_NAME',
    'KB_AUTO_CREATE','KB_ID','KB_NAME','VLM_MODEL_ID','VECTOR_BASE_URL','CONCURRENCY','HTTP_TIMEOUT_S',
    'UPLOAD_TIMEOUT_S','POLL_TIMEOUT_S','MAX_UPLOAD_MB','PROJECT_NAME','CHANNEL','EXPECTED_TENANT_ID',
    'EXPECTED_EMBED_DIM','EXPECTED_IMAGE_PROMPT')
$restore = @{}
try {
    foreach ($suffix in $names) {
        $var = 'BM_WEKNORA_' + $suffix
        $restore[$var] = [Environment]::GetEnvironmentVariable($var,'Process')
        if (!$restore[$var]) {
            [Environment]::SetEnvironmentVariable($var,[Environment]::GetEnvironmentVariable($var,'User'),'Process')
        }
    }
    $env:BM_WEKNORA_MODE = 'api'
    if (!$env:BM_WEKNORA_BASE_URL) { throw 'Set BM_WEKNORA_BASE_URL for the approved target workspace.' }
    if (!$env:BM_WEKNORA_LABEL_URL) { throw 'Set BM_WEKNORA_LABEL_URL for the preflighted label service.' }
    if ($Phase -ne 'prepare' -and !$env:BM_WEKNORA_API_KEY) { throw 'Missing BM_WEKNORA_API_KEY' }
    $pyArgs = @()
    if ([IO.Path]::GetFileNameWithoutExtension($Python) -eq 'py') { $pyArgs += '-3' }
    & $Python @pyArgs -IB (Join-Path $PSScriptRoot 'weknora_smoke.py') $Phase --root $Root
    if ($LASTEXITCODE -ne 0) { throw "WeKnora $Phase stopped ($LASTEXITCODE)" }
} finally {
    foreach ($var in $restore.Keys) { [Environment]::SetEnvironmentVariable($var,$restore[$var],'Process') }
}
