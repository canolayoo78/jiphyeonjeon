# SSAFY Group Call

Vue와 Spring Boot로 구성된 그룹 화상 회의 프로젝트입니다. 회의 목록과 상세 조회, 회원가입·로그인, 사용자 정보, 회의 이력 기능을 제공합니다.

## 기술 스택

| 구분 | 기술 |
| --- | --- |
| Frontend | Vue 3, Vite 5, Element Plus, Vue Router, Vuex, Axios |
| Backend | Java 11, Spring Boot 2.7, Spring Security, Spring Data JPA, QueryDSL |
| Database | MySQL 8 |
| Realtime | Kurento Media Server 6.18 |
| Auth | JWT |

## 사전 준비

- JDK 11 (`JAVA_HOME` 설정 필요)
- Node.js 20과 npm
- MySQL 8
- 화상 회의 기능 사용 시 Kurento Media Server 6.18

Gradle 6.9.4를 사용하므로 JDK 17 이상이 아닌 JDK 11로 실행하는 것을 권장합니다.

## 최초 실행

### 1. 데이터베이스 생성

```sql
DROP DATABASE IF EXISTS ssafy_web_db;
CREATE DATABASE ssafy_web_db COLLATE utf8mb4_general_ci;
```

DB 접속 정보가 다르면 `backend/src/main/resources/application.properties`의 URL, 사용자 이름, 비밀번호를 로컬 환경에 맞게 수정합니다. 백엔드가 시작될 때 `data.sql`의 샘플 데이터가 자동으로 입력됩니다.

### 2. 백엔드 실행

Windows PowerShell:

```powershell
cd backend
./gradlew.bat bootRun
```

macOS 또는 Linux:

```bash
cd backend
./gradlew bootRun
```

- API: `http://localhost:8080`
- Swagger UI: `http://localhost:8080/swagger-ui/index.html`

### 3. 프런트엔드 실행

새 터미널에서 실행합니다.

```powershell
cd frontend
npm ci
npm run dev
```

개발 서버는 `http://localhost:8083`에서 실행되며 `/api/v1` 요청을 백엔드로 전달합니다. `package-lock.json`이 없는 환경에서만 `npm install`을 사용합니다.

## 샘플 계정

| 항목 | 값 |
| --- | --- |
| 아이디 | `test-1` |
| 비밀번호 | `12345` |

샘플 계정은 초기 데이터 확인용이므로 일반 회원의 비밀번호 정책과 다릅니다.

## 프런트엔드 통합 빌드

```powershell
cd frontend
npm ci
npm run build
```

빌드 결과는 `backend/src/main/resources/dist`에 생성됩니다. 이후 백엔드를 재시작하면 `http://localhost:8080`에서 통합된 애플리케이션을 확인할 수 있습니다.

## 디렉터리 구조

```text
.
|-- backend/                         # Spring Boot API 서버
|   `-- src/main/
|       |-- java/com/ssafy/          # 컨트롤러, 서비스, 엔티티, 저장소
|       `-- resources/               # 설정, 초기 데이터, 프런트 빌드 결과
|-- frontend/                        # Vue 애플리케이션
|   |-- public/
|   `-- src/                         # 화면, 스토어, API, 공통 모듈
|-- README.md
`-- TEAM_RUN_GUIDE.md                # 팀원을 위한 간단한 실행 가이드
```

## 프로젝트 공유

소스 코드만 공유할 때 다음 생성물과 로컬 파일은 제외할 수 있습니다.

- `frontend/node_modules/`
- `backend/build/`
- `backend/.gradle/`
- `backend/src/main/resources/dist/`
- `.idea/`, `.vscode/`, `*.iml`, `*.log`

`package.json`, `package-lock.json`, Gradle Wrapper와 소스 디렉터리는 포함해야 합니다. `node_modules`는 폴더 전체를 삭제해도 `npm ci`로 복원할 수 있습니다.

`application.properties`, `.env`, 인증서와 키 저장소에는 실제 비밀번호나 비밀 키를 넣은 채 외부에 공유하지 않습니다. 저장소의 기본 설정값은 로컬 개발 용도로만 사용합니다.

## 문제 해결

- Gradle 실행 실패: `java -version`과 `JAVA_HOME`이 JDK 11을 가리키는지 확인합니다.
- DB 연결 실패: MySQL 실행 상태, DB 이름, 포트, 계정 권한을 확인합니다.
- 프런트 API 오류: 백엔드가 `8080` 포트에서 실행 중인지 확인합니다.
- 포트 충돌: `8080`, `8083`, `3306`, `8888` 포트 사용 여부를 확인합니다.
