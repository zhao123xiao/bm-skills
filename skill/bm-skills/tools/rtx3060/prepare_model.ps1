param([Parameter(Mandatory=$true)][string]$CheckpointDirectory,[switch]$CheckOnly)
$ErrorActionPreference='Stop'
$expected='63d01f9a7494560693b24767f4469d59c9d3266b31ff0a253e74d1e611442721';$size=1916645792
$dir=(Resolve-Path -LiteralPath $CheckpointDirectory).Path
$name='sdpose_wholebody_fp16.safetensors';$file=Join-Path $dir $name
function Test-Weight([string]$p){if(!(Test-Path -LiteralPath $p -PathType Leaf)){return $false};if((Get-Item -LiteralPath $p).Length -ne $size){return $false};return ((Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash.ToLowerInvariant() -eq $expected)}
if(Test-Path -LiteralPath $file){if(!(Test-Weight $file)){throw 'Existing weight does not match the pinned bytes. Never replaced.'};Write-Output 'Verified local SDPose model: size and SHA-256 OK.';exit 0}
if($CheckOnly){throw 'Pinned SDPose weight not installed; no download in CheckOnly mode.'}
$url='https://huggingface.co/Comfy-Org/SDPose/resolve/main/checkpoints/sdpose_wholebody_fp16.safetensors';$tmp=Join-Path $dir ($name+'.'+[guid]::NewGuid().ToString('N')+'.pending')
try {Write-Output 'Downloading ~1.92 GB of weights from Comfy-Org. No credentials required.'; & curl.exe --fail --show-error --location --proto '=https' --proto-redir '=https' --output $tmp $url;if($LASTEXITCODE -ne 0){throw 'Download did not finish'};if(!(Test-Weight $tmp)){throw 'Downloaded bytes mismatch; not installed'};[IO.File]::Move($tmp,$file);Write-Output 'Installed and verified.'}
finally {if(Test-Path -LiteralPath $tmp){Remove-Item -LiteralPath $tmp}}
