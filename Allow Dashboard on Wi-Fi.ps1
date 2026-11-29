$ErrorActionPreference = 'Stop'
$ip = Read-Host 'Enter this PC Wi-Fi IPv4 address (see ipconfig)'
$parsed = [System.Net.IPAddress]::Parse($ip)
if ($parsed.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork) { throw 'Enter an IPv4 address.' }
$bytes = $parsed.GetAddressBytes()
$private = ($bytes[0] -eq 10) -or ($bytes[0] -eq 172 -and $bytes[1] -ge 16 -and $bytes[1] -le 31) -or ($bytes[0] -eq 192 -and $bytes[1] -eq 168)
if (-not $private) { throw 'Use the PC Wi-Fi IPv4 address from a private LAN (10/8, 172.16/12, or 192.168/16).' }
Get-NetFirewallRule -Name 'JioTVDashboard-LAN' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -Name 'JioTVDashboard-LAN' -DisplayName 'Jio TV Dashboard (local Wi-Fi)' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8743 -LocalAddress $ip -RemoteAddress LocalSubnet -Profile Private | Out-Null
Write-Host "Allowed TCP 8743 to $ip from LocalSubnet on the Private profile. No router port forwarding was created."
