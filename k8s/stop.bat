@echo off
set "K3D=k3d"
where k3d >nul 2>&1
if errorlevel 1 set "K3D=%~dp0k3d.exe"
"%K3D%" cluster stop study-ncs
echo Cluster stopped. Start again: k8s\deploy.bat
pause
