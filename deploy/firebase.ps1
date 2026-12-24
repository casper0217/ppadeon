# Local checks by default. -Deploy is required for any public changes.
[CmdletBinding()]
param(
    [ValidatePattern('^[a-z][a-z0-9-]{4,28}[a-z0-9]$')][string]$ProjectId,
    [ValidatePattern('^[a-z0-9]{20}$')][string]$SupabaseRef,
    [ValidatePattern('^https://[a-z0-9.-]+$')][string]$Origin,
    [switch]$Deploy
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
function Invoke-CheckedCommand {
    param([string]$Executable, [string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Executable failed ($LASTEXITCODE)" }
}

Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $config = Get-Content -Raw firebase.json | ConvertFrom-Json
    $run = $config.hosting.rewrites[0].run
    if ($config.hosting.public -ne "web/build24" -or $config.hosting.rewrites[0].source -ne "/api/**") {
        throw "Check the Firebase Hosting root and rewrite order."
    }
    if ($Deploy) {
        if (!$ProjectId -or !$SupabaseRef) { throw "Specify -ProjectId and -SupabaseRef." }
        if (!$Origin) { $Origin = "https://$ProjectId.web.app" }
        foreach ($cmd in @("firebase", "gcloud")) { Get-Command $cmd | Out-Null }
    }
    Push-Location web
    try {
        if (Get-Command npm -ErrorAction SilentlyContinue) {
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

    if (!$Deploy) {
        Write-Host "Local checks passed. No cloud changes."
        return
    }

    $account = "ppadeon-run@$ProjectId.iam.gserviceaccount.com"
    $bindings = @()
    foreach ($pair in @("PPA_DATABASE_URL=ppadeon-db-url","SUPABASE_SECRET_KEY=ppadeon-storage-key","PPA_ADMIN_PASSWORD=ppadeon-admin-password")) {
        $name, $secret = $pair.Split("=")
        $version = Invoke-CheckedCommand "gcloud" @("secrets","versions","describe","latest","--secret=$secret","--project=$ProjectId","--format=value(name)")
        $number = ($version -split "/")[-1]
        if ($number -notmatch '^\d+$') { throw "Missing version for $secret" }
        $bindings += "$name=$secret" + ":" + $number
    }
    Invoke-CheckedCommand "gcloud" @(
        "run","deploy",$run.serviceId,"--source=web","--project=$ProjectId","--region=$($run.region)",
        "--service-account=$account","--allow-unauthenticated","--memory=2Gi","--cpu=1",
        "--concurrency=2","--max-instances=3","--min-instances=0","--timeout=60s",
        "--update-env-vars=PPA_CLOUD=1,PPA_DEMO=0,PPA_PUBLIC_URL=$Origin,SUPABASE_URL=https://$SupabaseRef.supabase.co",
        "--update-secrets=$($bindings -join ',')"
    )
    Invoke-CheckedCommand "firebase" @("deploy","--only","hosting","--project",$ProjectId)
    $health = Invoke-RestMethod -Uri "$Origin/api/health" -TimeoutSec 45
    if (!$health.ok -or !$health.cloud) { throw "Cloud health check failed" }
    $state = Invoke-RestMethod -Uri "$Origin/api/state" -TimeoutSec 45
    if ($state.demo -ne $false -or $state.user) { throw "Unexpected production state" }
    Write-Host "Verified Hosting and API at $Origin"
} finally { Pop-Location }
