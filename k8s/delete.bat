@echo off
set "K3D=k3d"
where k3d >nul 2>&1
if errorlevel 1 set "K3D=%~dp0k3d.exe"
set "ANSWER="
set /p "ANSWER=Delete cluster study-ncs with all data? Type y and press Enter: "
if /i not "%ANSWER%"=="y" (
  echo Cancelled.
  pause
  exit /b 0
)
"%K3D%" cluster delete study-ncs
echo Cluster deleted.
pause
