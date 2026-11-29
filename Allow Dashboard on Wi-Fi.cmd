@echo off
powershell.exe -NoProfile -Command "New-NetFirewallRule -Name 'JioTVDashboard-LAN' -DisplayName 'Jio TV Dashboard (local Wi-Fi)' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8743 -LocalAddress 192.168.31.139 -RemoteAddress 192.168.31.0/24 -InterfaceAlias Wi-Fi -Profile Any -ErrorAction Stop"
if errorlevel 1 echo Run this file as Administrator to allow the dashboard on your local Wi-Fi.
pause
