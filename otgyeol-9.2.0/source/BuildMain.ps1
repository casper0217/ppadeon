$ErrorActionPreference='Stop'
$csc="$env:windir/Microsoft.NET/Framework64/v4.0.30319/csc.exe"
& $csc /nologo /target:winexe /platform:x64 /codepage:65001 "/win32icon:$PSScriptRoot\main_theme.ico" "/out:$PSScriptRoot\..\Otgyeol.exe" /r:System.Web.Extensions.dll /r:System.Security.dll "$PSScriptRoot\ui.cs" "$PSScriptRoot\Training68.cs" "$PSScriptRoot\Review.cs" "$PSScriptRoot\FirstRun.cs"
if($LASTEXITCODE){throw 'Build failed'}
