$ErrorActionPreference='Stop'
$b=Split-Path $PSScriptRoot
$a=Join-Path $b app
& "$env:windir/Microsoft.NET/Framework64/v4.0.30319/csc.exe" /nologo /target:winexe /platform:x64 /codepage:65001 "/win32icon:$a\maemuse.ico" "/out:$b\매무새.exe" /r:System.Web.Extensions.dll "/r:$b\Microsoft.Web.WebView2.Core.dll" "/r:$b\Microsoft.Web.WebView2.WinForms.dll" "/resource:$PSScriptRoot\bridge.js,bridge.js" "$PSScriptRoot\Center.cs"
if($LASTEXITCODE){throw 'Build failed'}
