# Local NTFS junction; does not copy files, download anything or change Python.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$ComfyRoot)
$ErrorActionPreference = 'Stop'
$root = (Get-Item -LiteralPath $ComfyRoot).FullName
if (!(Test-Path -LiteralPath (Join-Path $root 'main.py') -PathType Leaf)) {
    $root = Join-Path $root 'ComfyUI'
}
$custom = Join-Path $root 'custom_nodes'
if (!(Test-Path -LiteralPath (Join-Path $root 'main.py') -PathType Leaf) -or
    !(Test-Path -LiteralPath $custom -PathType Container)) {
    throw 'Specify the ComfyUI directory containing main.py and custom_nodes (or its portable parent).'
}
$source = (Get-Item -LiteralPath (Join-Path $PSScriptRoot 'whitebox3d')).FullName
$dest = Join-Path $custom 'whitebox3d'
if (!(Test-Path -LiteralPath (Join-Path $PSScriptRoot '..\tools\light_probe.py') -PathType Leaf)) {
    throw 'Keep the full bm-skills checkout/package together, not just its node folder.'
}
if ($source.StartsWith($custom + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Keep the checkout outside custom_nodes to avoid double-loading.'
}
$existing = Get-Item -LiteralPath $dest -Force -ErrorAction SilentlyContinue
if ($null -ne $existing) {
    if ($existing.LinkType -eq 'Junction' -and @($existing.Target).Count -eq 1 -and
        [IO.Path]::GetFullPath([string](@($existing.Target)[0])) -eq $source) {
        Write-Output "OK: already linked to $source"
        return
    }
    throw "Refusing to replace $dest. Back up and move the old plugin OUTSIDE all custom_nodes directories first."
}
New-Item -ItemType Junction -Path $dest -Target $source -ErrorAction Stop | Out-Null
Write-Output "OK: $dest -> $source"
Write-Output 'Restart your own ComfyUI and run verify_whitebox3d.py on its local port.'
