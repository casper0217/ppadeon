# Local checks by default. -Deploy is required for any public changes.
[CmdletBinding()]
param(
    [ValidatePattern('^[a-z][a-z0-9-]{4,28}[a-z0-9]$')][string]$ProjectId,
    [ValidatePattern('^[a-z0-9]{20}$')][string]$SupabaseRef,
    [ValidatePattern('^https://[a-z0-9.-]+$')][string]$Origin,
    [switch]$CheckCloud,
    [ValidateSet("0","1")][string]$PreviewCatalog,
    [switch]$Deploy
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
function Invoke-CheckedCommand {
    param([string]$Executable, [string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Executable failed ($LASTEXITCODE)" }
}

$originalPath = $env:Path
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    # Firebase CLI and npm's build subprocesses both need node on PATH.
    if ($env:OS -eq 'Windows_NT' -and (Test-Path -LiteralPath 'web/.tools/node/node.exe')) {
        $nodeDir = (Resolve-Path -LiteralPath 'web/.tools/node').Path
        $env:Path = "$nodeDir;$originalPath"
    }
    if (!(Get-Command node -CommandType Application -ErrorAction SilentlyContinue)) {
        throw "Install Node.js 24 and reopen PowerShell, or extract it to web/.tools/node."
    }
    if (($Deploy -or $CheckCloud) -and (Test-Path -LiteralPath ".env")) {
        # Parse only public deployment identifiers. Never execute dotenv content.
        $settings = @{}
        foreach ($line in Get-Content -LiteralPath ".env" -Encoding utf8) {
            if ($line -match '^\s*(FIREBASE_PROJECT_ID|SUPABASE_PROJECT_REF|PPA_PUBLIC_URL)\s*=\s*([^#]*)') {
                $settings[$Matches[1]] = $Matches[2].Trim().Trim('"').Trim("'")
            }
        }
        if (!$ProjectId -and $settings["FIREBASE_PROJECT_ID"]) { $ProjectId = $settings["FIREBASE_PROJECT_ID"] }
        if (!$SupabaseRef -and $settings["SUPABASE_PROJECT_REF"]) { $SupabaseRef = $settings["SUPABASE_PROJECT_REF"] }
        if (!$Origin -and $settings["PPA_PUBLIC_URL"] -and $ProjectId -eq $settings["FIREBASE_PROJECT_ID"]) {
            $Origin = $settings["PPA_PUBLIC_URL"]
        }
    }
    $config = Get-Content -Raw firebase.json | ConvertFrom-Json
    $run = $config.hosting.rewrites[0].run
    if ($config.hosting.public -ne "web/build24" -or $config.hosting.rewrites[0].source -ne "/api/**") {
        throw "Check the Firebase Hosting root and rewrite order."
    }
    if ($Deploy -or $CheckCloud) {
        if ($ProjectId -cnotmatch '^[a-z][a-z0-9-]{4,28}[a-z0-9]$' -or $SupabaseRef -cnotmatch '^[a-z0-9]{20}$') {
            throw "Check FIREBASE_PROJECT_ID and SUPABASE_PROJECT_REF in the repository root .env or pass -ProjectId and -SupabaseRef."
        }
        if ($Origin -and $Origin -cnotmatch '^https://[a-z0-9.-]+$') { throw "Invalid PPA_PUBLIC_URL" }
        if (!$Origin) { $Origin = "https://$ProjectId.web.app" }
        $firebaseTool = "firebase"
        $firebaseArgs = @()
        if (!(Get-Command firebase -ErrorAction SilentlyContinue) -and (Test-Path web/data/firebase-tools/node_modules/firebase-tools/lib/bin/firebase.js)) {
            $firebaseTool = "node"
            $firebaseArgs = @("web/data/firebase-tools/node_modules/firebase-tools/lib/bin/firebase.js")
        }
        $gcloudTool = "gcloud"
        if (!(Get-Command gcloud -ErrorAction SilentlyContinue) -and (Test-Path web/.tools/google-cloud-sdk/bin/gcloud.cmd)) {
            $gcloudTool = (Resolve-Path web/.tools/google-cloud-sdk/bin/gcloud.cmd).Path
        }
        $missing = @()
        foreach ($cmd in @($firebaseTool, $gcloudTool)) {
            if (!(Get-Command $cmd -ErrorAction SilentlyContinue)) { $missing += $cmd }
        }
        if ($missing.Count) { throw "Missing cloud tools: $($missing -join ', ')" }
        Invoke-CheckedCommand $firebaseTool ($firebaseArgs + @("hosting:sites:list", "--project", $ProjectId, "--non-interactive"))
        $billing = Invoke-CheckedCommand $gcloudTool @("billing","projects","describe",$ProjectId,"--format=value(billingEnabled)")
        if ($billing -ne "True") { throw "Check billing for $ProjectId before Cloud Run deployment." }
        $account = "ppadeon-run@$ProjectId.iam.gserviceaccount.com"
        Invoke-CheckedCommand $gcloudTool @("iam","service-accounts","describe",$account,"--project=$ProjectId","--format=value(email)")
    }
    Push-Location web
    try {
        if ($env:OS -eq 'Windows_NT' -and (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
            $npmTool = "npm.cmd"
            $npmArgs = @()
        } elseif (Get-Command npm -ErrorAction SilentlyContinue) {
            $npmTool = "npm"
            $npmArgs = @()
        } elseif (Test-Path .tools/package/bin/npm-cli.js) {
            $npmTool = "node"
            $npmArgs = @(".tools/package/bin/npm-cli.js")
        } else { throw "Install Node.js 24 and npm first." }
        if ($Deploy -or !(Test-Path node_modules)) {
            Invoke-CheckedCommand $npmTool ($npmArgs + @("ci"))
        }
        Invoke-CheckedCommand $npmTool ($npmArgs + @("run", "build"))
        $python = if ($env:OS -eq 'Windows_NT') { ".venv/Scripts/python.exe" } else { ".venv/bin/python" }
        Invoke-CheckedCommand $python @("-m", "pytest", "-q")
    } finally { Pop-Location }

    if (!$Deploy -and !$CheckCloud) {
        Write-Host "Local checks passed. No cloud changes."
        return
    }

    $bindings = @()
    $pairs = @("PPA_DATABASE_URL=ppadeon-db-url","SUPABASE_SECRET_KEY=ppadeon-storage-key","PPA_ADMIN_PASSWORD=ppadeon-admin-password")
    if ($ProjectId -eq "seasac-86bb2") {
        $pairs += "/etc/ppadeon-qa/logins.json=ppadeon-qa-logins"
        foreach ($provider in @("google","kakao","naver")) {
            foreach ($field in @("id","secret")) {
                $envName = "PPA_${provider}_CLIENT_${field}".ToUpperInvariant()
                $pairs += "$envName=ppadeon-$provider-client-$field"
            }
        }
    }
    foreach ($pair in $pairs) {
        $name, $secret = $pair.Split("=")
        $version = Invoke-CheckedCommand $gcloudTool @("secrets","versions","describe","latest","--secret=$secret","--project=$ProjectId","--format=json(name,state)") | ConvertFrom-Json
        if ($version.state -ne "ENABLED") { throw "Disabled secret version for $secret" }
        $number = ($version.name -split "/")[-1]
        if ($number -notmatch '^\d+$') { throw "Missing version for $secret" }
        $bindings += "$name=$secret" + ":" + $number
    }
    if ($CheckCloud) {
        Write-Host "Hosting site list, billing, service account and secret version metadata checked. No deployment."
        return
    }
    $runtimeEnv = "PPA_CLOUD=1,PPA_DEMO=0,PPA_PUBLIC_URL=$Origin,SUPABASE_URL=https://$SupabaseRef.supabase.co"
    if ($PreviewCatalog) { $runtimeEnv += ",PPA_PREVIEW_CATALOG=$PreviewCatalog" }
    Invoke-CheckedCommand $gcloudTool @(
        "run","deploy",$run.serviceId,"--quiet","--source=web","--project=$ProjectId","--region=$($run.region)",
        "--service-account=$account","--allow-unauthenticated","--memory=2Gi","--cpu=1",
        "--concurrency=2","--max-instances=3","--min-instances=0","--timeout=60s",
        "--update-env-vars=$runtimeEnv",
        "--update-secrets=$($bindings -join ',')"
    )
    Invoke-CheckedCommand $firebaseTool ($firebaseArgs + @("deploy","--only","hosting","--project",$ProjectId,"--non-interactive"))
    $health = Invoke-RestMethod -Uri "$Origin/api/health" -TimeoutSec 45
    if (!$health.ok -or !$health.cloud) { throw "Cloud health check failed" }
    $state = Invoke-RestMethod -Uri "$Origin/api/state" -TimeoutSec 45
    if ($state.demo -ne $false -or $state.user) { throw "Unexpected production state" }
    if ($ProjectId -eq "seasac-86bb2") {
        $social = Invoke-RestMethod -Uri "$Origin/api/social/providers" -TimeoutSec 45
        if (!$social.google -or !$social.kakao -or !$social.naver) { throw "Missing OAuth configuration" }
    }
    Write-Host "Verified Hosting and API at $Origin"
} finally {
    $env:Path = $originalPath
    Pop-Location
}
