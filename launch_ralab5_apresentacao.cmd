@echo off
setlocal

rem Opcao 5 do menu: API Beta na porta 8010 e Quick Tunnel trycloudflare.
rem Nao usa a porta 8000 nem a configuracao Cloudflare da instalacao original.
cd /d "%~dp0"

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\assert_postgres_beta.ps1"
if errorlevel 1 exit /b %errorlevel%

start "RaLab5 Beta Apresentacao API" "%~dp0launch_ralab5_test.cmd" -ListenHost 127.0.0.1 -Presentation %*

where cloudflared >nul 2>&1
if errorlevel 1 (
	echo cloudflared nao esta no PATH. A API fica em http://127.0.0.1:8010 e o tunnel nao foi aberto.
	exit /b 0
)

start "RaLab5 Beta trycloudflare" cmd /k "cloudflared tunnel --url http://127.0.0.1:8010"

endlocal
