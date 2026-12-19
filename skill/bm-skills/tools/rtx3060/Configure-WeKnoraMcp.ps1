[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Endpoint)
$ErrorActionPreference = 'Stop'
$serverName = 'bm-skills-weknora-readonly'
$endpoint = $Endpoint.Trim()
$uri = $null
if (-not [Uri]::TryCreate($endpoint, [UriKind]::Absolute, [ref]$uri) -or $uri.Scheme -ne 'https' -or !$uri.Host -or !$uri.AbsolutePath.StartsWith('/mcp/')) { throw 'Endpoint must be an approved HTTPS WeKnora MCP URL. No system changes were made.' }
$claude = Get-Command claude -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $claude) { throw 'Claude Code CLI is not installed or is not on PATH. No system changes were made.' }
$listed = (& $claude.Source mcp list 2>$null | Out-String)
if ($listed -match [regex]::Escape($serverName)) { throw 'This user-scope MCP entry already exists. Inspect/remove it first; this script does not overwrite it.' }
$helper = Join-Path $PSScriptRoot 'Get-WeKnoraHeaders.ps1'
if (-not (Test-Path -LiteralPath $helper -PathType Leaf)) { throw 'The local credential helper is missing. No system changes were made.' }
$secretDir = Join-Path $env:USERPROFILE '.bm-skills\secrets'
$secretFile = Join-Path $secretDir 'weknora-readonly-token.dpapi'
New-Item -ItemType Directory -Path $secretDir -Force | Out-Null
$identity = [Security.Principal.WindowsIdentity]::GetCurrent().Name
& icacls.exe $secretDir /inheritance:r /grant:r "${identity}:(OI)(CI)F" *> $null
if ($LASTEXITCODE -ne 0) { throw 'Could not restrict the local credential directory. No MCP entry was added.' }
$secret = Read-Host 'Enter the separately issued, read-only WeKnora MCP token' -AsSecureString
if ($secret.Length -lt 16) { throw 'Token is empty or implausibly short; no MCP entry was added.' }
$encrypted = ConvertFrom-SecureString -SecureString $secret
[IO.File]::WriteAllText($secretFile, $encrypted, [Text.UTF8Encoding]::new($false))
& icacls.exe $secretFile /inheritance:r /grant:r "${identity}:F" *> $null
if ($LASTEXITCODE -ne 0) {
    Remove-Item -LiteralPath $secretFile -Force -ErrorAction SilentlyContinue
    throw 'Could not restrict the local credential file. No MCP entry was added.'
}
$config = @{
    type = 'http'
    url = $endpoint
    headersHelper = "powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$helper`""
} | ConvertTo-Json -Compress
$result = & $claude.Source mcp add-json $serverName $config --scope user 2>&1
if ($LASTEXITCODE -ne 0) {
    Remove-Item -LiteralPath $secretFile -Force -ErrorAction SilentlyContinue
    throw 'Claude Code did not accept the MCP configuration; the encrypted credential was removed. Review Claude Code output.'
}
Write-Output "Added user-scope, read-only WeKnora MCP server: $serverName"
Write-Output 'Credential is stored with Windows CurrentUser DPAPI and user-only ACLs; no token was written to this skill or Git.'
Write-Output 'Open Claude Code, run /mcp, confirm the server is connected, then search a known rule from the approved knowledge base.'
