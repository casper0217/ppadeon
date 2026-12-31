$ErrorActionPreference='Stop'
$b=Split-Path $PSScriptRoot
& "$env:windir/Microsoft.NET/Framework64/v4.0.30319/csc.exe" /nologo /target:winexe /platform:x64 /codepage:65001 "/win32icon:$b\app\maemuse.ico" "/out:$b\매무새 비교.next.exe" /r:System.Web.Extensions.dll "/r:$b\Microsoft.Web.WebView2.Core.dll" "/r:$b\Microsoft.Web.WebView2.WinForms.dll" "$PSScriptRoot\Compare.cs"
if($LASTEXITCODE){throw 'Build failed'}
$dest=Join-Path $b '매무새 비교.exe'
if(Test-Path -LiteralPath $dest){Move-Item -LiteralPath $dest -Destination ($dest+'.'+[guid]::NewGuid().ToString('N')+'.bak')}
Move-Item -LiteralPath (Join-Path $b '매무새 비교.next.exe') -Destination $dest
