@echo off
setlocal

rem Beta: o lançador PowerShell lê o .env desta árvore e impõe os caminhos locais.
rem Não define variáveis de utilizador do Windows.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_ralab5_test.ps1" -ListenHost 127.0.0.1 -UseProxyHeaders -ForwardedAllowIps 127.0.0.1 %*

endlocal