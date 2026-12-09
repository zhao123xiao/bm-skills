[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$tokenPath = if ($env:BM_WEKNORA_TOKEN_FILE) {
    $env:BM_WEKNORA_TOKEN_FILE
} else {
    Join-Path $env:USERPROFILE '.bm-skills\secrets\weknora-readonly-token.dpapi'
}
if (-not (Test-Path -LiteralPath $tokenPath -PathType Leaf)) { exit 4 }
$secureToken = $null
$plainToken = $null
$ptr = [IntPtr]::Zero
try {
    $encrypted = [System.IO.File]::ReadAllText($tokenPath).Trim()
    if (-not $encrypted) { exit 4 }
    $secureToken = ConvertTo-SecureString -String $encrypted
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureToken)
    $plainToken = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    if (-not $plainToken) { exit 4 }
    $json = @{ Authorization = "Bearer $plainToken" } | ConvertTo-Json -Compress
    [Console]::Out.WriteLine($json)
    exit 0
}
catch {
    [Console]::Error.WriteLine('Could not read the local protected WeKnora credential.')
    exit 5
}
finally {
    if ($ptr -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
    $plainToken = $null
    $secureToken = $null
}
