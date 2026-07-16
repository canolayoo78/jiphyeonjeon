# Team Run Guide

## Required Environment

- Java 11
- Node.js 20
- MySQL 8
- MySQL account: `root / 1234`

## First Run

```sql
DROP DATABASE IF EXISTS ssafy_web_db;
CREATE DATABASE ssafy_web_db COLLATE utf8mb4_general_ci;
```

초기 계정:

- ID: `test-1`
- Password: `12345`

## Run Backend

```powershell
cd backend
.\gradlew.bat bootRun
```

- Service: `http://localhost:8080`
- Swagger: `http://localhost:8080/swagger-ui/index.html`

## Run Frontend

```powershell
cd frontend
npm install
npm run dev
```

개발 서버는 `http://localhost:8083`에서 실행됩니다.

## Build Frontend Into Backend

```powershell
cd frontend
npm run build
```

빌드 결과는 `backend/src/main/resources/dist`에 생성됩니다.
