# Dashboard startup helper. Install Python dependencies once first.
@echo off
set /p "JIO_TV_SERIAL=Enter the TV ADB endpoint shown by adb devices (IP:port): "
set /p "JIO_TV_BIND=Enter this PCs Wi-Fi IPv4 address: "
if "%JIO_TV_SERIAL%"=="" exit /b 1
if "%JIO_TV_BIND%"=="" exit /b 1
py -3 "%~dp0dashboard.py" --serial "%JIO_TV_SERIAL%" --bind "%JIO_TV_BIND%"
pause
