@echo off
setlocal
cd /d "%~dp0.."

set "CLUSTER=study-ncs"
set "NS=study-ncs"
set "BUILDX_NO_DEFAULT_ATTESTATIONS=1"

set "K3D=k3d"
where k3d >nul 2>&1
if errorlevel 1 set "K3D=%~dp0k3d.exe"
"%K3D%" version >nul 2>&1
if errorlevel 1 (
  echo k3d not found. Install it: winget install k3d.k3d
  echo Or put k3d.exe into the k8s folder
  goto :fail
)
where kubectl >nul 2>&1
if errorlevel 1 (
  echo kubectl not found. It comes with Docker Desktop, or: winget install Kubernetes.kubectl
  goto :fail
)
docker info >nul 2>&1
if errorlevel 1 (
  echo Docker Desktop is not running. Start it and try again.
  goto :fail
)
if not exist .env (
  echo No .env file in the project root. Copy .env.example to .env and set passwords.
  goto :fail
)
for %%V in (POSTGRES_USER POSTGRES_PASSWORD POSTGRES_DB AUTH_DB_PASSWORD PLAN_DB_PASSWORD SOCIAL_DB_PASSWORD JWT_SECRET RABBITMQ_USER RABBITMQ_PASSWORD) do (
  findstr /B /C:"%%V=" .env >nul || (echo Missing line in .env: %%V & goto :fail)
)

echo.
echo ===== Stopping docker compose - k3s needs ports 8080, 3000, 9090, 15672 =====
docker compose stop >nul 2>&1

echo.
echo ===== k3s cluster =====
"%K3D%" cluster get %CLUSTER% >nul 2>&1
if errorlevel 1 (
  echo Creating cluster %CLUSTER%, first time takes 1-3 minutes...
  "%K3D%" cluster create --config k8s\k3d-cluster.yaml || goto :fail
) else (
  "%K3D%" cluster start %CLUSTER% >nul 2>&1
)
kubectl config use-context k3d-%CLUSTER% >nul || goto :fail

echo.
echo ===== Building images =====
docker compose build auth-service plan-service social-service || goto :fail
docker build -t study-ncs/gateway:local -f gateway/Dockerfile . || goto :fail

echo.
echo ===== Importing images into k3s =====
"%K3D%" image import -c %CLUSTER% study-ncs/auth-service:local study-ncs/plan-service:local study-ncs/social-service:local study-ncs/gateway:local || goto :fail

echo.
echo ===== Secrets and configs =====
kubectl apply -f k8s\manifests\00-namespace.yaml || goto :fail
kubectl -n %NS% create secret generic planner-secrets --from-env-file=.env --dry-run=client -o yaml | kubectl apply -f - || goto :fail
kubectl -n %NS% create configmap db-init --from-file=db\init.sql --dry-run=client -o yaml | kubectl apply -f - || goto :fail
kubectl -n %NS% create configmap grafana-datasources --from-file=monitoring\grafana\provisioning\datasources\prometheus.yml --dry-run=client -o yaml | kubectl apply -f - || goto :fail
kubectl -n %NS% create configmap grafana-providers --from-file=monitoring\grafana\provisioning\dashboards\dashboards.yml --dry-run=client -o yaml | kubectl apply -f - || goto :fail
kubectl -n %NS% create configmap grafana-dashboards --from-file=monitoring\grafana\dashboards\study-ncs-planner.json --dry-run=client -o yaml | kubectl apply -f - || goto :fail

echo.
echo ===== Starting services =====
kubectl apply -f k8s\manifests || goto :fail
kubectl -n %NS% rollout restart deployment/auth-service deployment/plan-service deployment/social-service deployment/gateway deployment/grafana >nul

echo.
echo ===== Waiting for everything to start - first time up to 5 minutes =====
for %%D in (statefulset/postgres statefulset/rabbitmq deployment/auth-service deployment/plan-service deployment/social-service deployment/gateway deployment/prometheus deployment/grafana) do (
  kubectl -n %NS% rollout status %%D --timeout=600s || goto :fail
)

echo.
kubectl -n %NS% get pods -o wide
echo.
echo DONE. The project is running in Kubernetes (k3s):
echo   Site:        http://localhost:8080
echo   Status:      http://localhost:8080/status.html
echo   Grafana:     http://localhost:3000
echo   Prometheus:  http://localhost:9090/targets
echo   RabbitMQ:    http://localhost:15672
pause
exit /b 0

:fail
echo.
echo ERROR, see the output above. Pods: kubectl -n %NS% get pods
pause
exit /b 1
