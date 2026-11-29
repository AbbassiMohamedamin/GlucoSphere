@echo off
REM ============================================================
REM  GlucoSphere - one-click launcher
REM  Starts postgres, neo4j, api and web via Docker Compose.
REM ============================================================
cd /d "%~dp0"

echo.
echo  ==============================================
echo   GlucoSphere - starting the full stack...
echo  ==============================================
echo.

REM First run? Copy .env if missing
if not exist .env (
    echo  No .env found - copying from .env.example
    copy .env.example .env >nul
    echo  NOTE: edit .env and set SECRET_KEY before exposing this anywhere.
    echo.
)

REM Make sure Docker Desktop is running
docker info >nul 2>&1
if errorlevel 1 (
    echo  Docker is not running. Starting Docker Desktop...
    start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
    echo  Waiting for Docker to come up...
    :waitdocker
    timeout /t 5 /nobreak >nul
    docker info >nul 2>&1
    if errorlevel 1 goto waitdocker
)

echo  Building and starting containers...
docker compose up -d --build
if errorlevel 1 (
    echo.
    echo  FAILED to start the stack. Check Docker Desktop and run:
    echo    docker compose up -d --build
    pause
    exit /b 1
)

echo.
echo  Waiting for services to become healthy...
:waitapi
timeout /t 5 /nobreak >nul
curl -sf http://localhost:8000/health >nul 2>&1
if errorlevel 1 goto waitapi

echo.
echo  ==============================================
echo   Stack is up!
echo.
echo   Web app   http://localhost:5173
echo   API docs  http://localhost:8000/docs
echo   Neo4j     http://localhost:7474
echo.
echo   Demo logins  (password: glucose123)
echo     patient   amira@example.com
echo     clinician dr.said@example.com
echo     admin     admin@example.com
echo  ==============================================
echo.

start "" http://localhost:5173

REM Keep the window open so logs/errors are visible
pause
