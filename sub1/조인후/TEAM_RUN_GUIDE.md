# Team Run Guide

## Required Local Environment

- Java 11
- Node.js
- MySQL 8
- MySQL account: `root / 1234`

## First Run

Create the database once before running the backend.

```sql
DROP DATABASE IF EXISTS ssafy_web_db;
CREATE DATABASE ssafy_web_db COLLATE utf8mb4_general_ci;
```

The backend runs `backend/src/main/resources/data.sql` automatically and inserts the initial sample data.

Initial login account:

- ID: `test-1`
- Password: `12345`

## Run Backend

```bash
cd backend
./gradlew.bat bootRun
```

Backend URL:

- `http://localhost:8080`
- Swagger: `http://localhost:8080/swagger-ui/index.html`

## Run Frontend In Development

```bash
cd frontend
npm install
npm run dev
```

Frontend dev URL:

- `http://localhost:8083`

## Build Frontend Into Backend

Use this when sharing a backend-served build through `localhost:8080`.

```bash
cd frontend
npm install
npm run build
```

Then restart the backend.

## Sharing The Project

Recommended:

1. Share the repository through Git.
2. If Git is not available, share a zip file without heavy/generated folders:
   - Exclude `frontend/node_modules`
   - Exclude `backend/build`
   - Exclude `.gradle`

The committed source files plus `backend/src/main/resources/data.sql` are enough for teammates to recreate the database and run the project.
