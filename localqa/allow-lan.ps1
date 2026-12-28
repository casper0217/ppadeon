param([Parameter(Mandatory)][ipaddress]$Address, [switch]$Remove)
$ErrorActionPreference = "Stop"
$ip = $Address.IPAddressToString
if ($ip -notmatch '^(10\.|172\.(1[6-9]|2[0-9]|3[01])\.|192\.168\.)') { throw "Private IPv4 required" }
$net = Get-NetIPAddress -AddressFamily IPv4 -IPAddress $ip -AddressState Preferred
if ($net.PrefixLength -ne 24) { throw "This helper only supports /24 networks." }
$name = "PPadeon-QA-8715-$ip"
if ($Remove) {
    Remove-NetFirewallRule -Name $name
    exit
}
$listener = Get-NetTCPConnection -LocalAddress $ip -LocalPort 8715 -State Listen
$process = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
if ($process.Name -ne "python.exe" -or $process.CommandLine -notmatch 'localqa[\\/]serve\.py') {
    throw "Start the PPadeon QA server first."
}
if (-not (Get-NetFirewallRule -Name $name -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName "PPadeon QA HTTPS $ip port 8715" -Name $name -Direction Inbound -Action Allow -Protocol TCP -LocalAddress $ip -LocalPort 8715 -RemoteAddress ($ip -replace '\.\d+$','.0/24') -InterfaceAlias $net.InterfaceAlias -Program $process.ExecutablePath -Profile Private,Public -EdgeTraversalPolicy Block | Out-Null
}
Get-NetFirewallRule -Name $name | Select-Object Name, Enabled, Action
