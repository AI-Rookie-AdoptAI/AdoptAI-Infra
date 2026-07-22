# AdoptAI-Infra
2026년 전국민 AI Rookie의 인프라 레포지토리입니다.

## 실행 방법

### 0. 사전 준비

- Docker Desktop (Docker Engine + Compose v2) 설치
- **INFRA 레포만 clone해도 다른 레포가 자동으로 내려받아지지는 않는다.**
  INFRA를 clone한 뒤 아래의 `make bootstrap`을 **최초 한 번 수동 실행**해야 한다.
- bootstrap은 INFRA와 나란히 `BE`, `FE`, `STT`, `VISION`을 clone한다.
  이미 clone된 레포는 건너뛰며, 기존 레포를 자동으로 pull하지는 않는다.
- `deploy/.env.example`을 복사해 `deploy/.env`를 생성한다.

```bash
git clone https://github.com/AI-Rookie-AdoptAI/AdoptAI-Infra INFRA
cd INFRA
make bootstrap
cp deploy/.env.example deploy/.env
```

최종 폴더 구조는 다음과 같아야 한다.

```text
adoptAI/
├── BE/
├── FE/
├── STT/
├── VISION/
└── INFRA/
```

### 1. `make local` — FE + BE 개발용 (모델 불필요)

STT/Vision 자리를 `mock` 서비스가 대신 응답한다. FE, BE, Redis, Postgres(`db`), nginx가 뜬다.

```bash
make local
```

- 접속: `http://localhost/` (nginx 경유 FE), `http://localhost:3000/` (FE 직접 접근), 또는 `http://localhost:8000/docs` (BE FastAPI docs 직접 접근)
- Postgres: `localhost:5432` (`adoptai` / `adoptai`)

종료: `make down` / 로그: `make logs`

### 2. `make local-ml` — 실모델 CPU 추론 포함 (통합 테스트용)

```bash
make local-ml
```

실모델과 Vertex AI 자격 증명이 필요하므로 첫 실행 전 `deploy/.env`와 모델 산출물 경로를
확인해야 한다. `make prod-config`는 `ml` 프로필을 포함한 실제 배포 구성을 렌더링한다.

### 3. `make prod-config` — 배포용 compose 렌더링 확인 (컨테이너 실행 없음)

```bash
make prod-config
```

`deploy/versions.env`에 채워진 이미지 태그로 실제 배포될 설정을 미리 확인할 때 사용.

## 업로드 저장소 (Supabase Storage)

사진/오디오 업로드는 **Supabase Storage의 S3 호환 엔드포인트**로 올라간다.
`deploy/.env`의 `S3_ENDPOINT_URL` / `S3_ACCESS_KEY_ID` / `S3_SECRET_ACCESS_KEY`가
**모두 채워졌을 때만** S3를 쓰고, 비어 있으면 `LOCAL_UPLOAD_DIR` + `/static` 서빙으로
폴백한다 — 자격증명 없이도 `make local`이 그대로 돌아간다.

설정 순서:

1. Supabase 대시보드 → Storage에서 **public 버킷** 생성 (예: `adoptai-uploads`).
   사진은 공고에 실려 공개되고 URL이 DB(`announcement.photos`)와 내려받은 공고
   파일에 그대로 박히므로, 만료되는 presigned URL 대신 public을 쓴다.
2. Storage → **S3 Access Keys**에서 키 발급 (anon/service key와 다른 별도 키다).
3. `deploy/.env`에 채우기:

```
S3_ENDPOINT_URL=https://<project-ref>.storage.supabase.co/storage/v1/s3
SUPABASE_URL=https://<project-ref>.supabase.co
S3_ACCESS_KEY_ID=...
S3_SECRET_ACCESS_KEY=...
S3_BUCKET=adoptai-uploads
S3_REGION=ap-northeast-2   # 프로젝트 리전과 반드시 일치 (다르면 서명 실패)
```

주의할 점:

- `S3_REGION`이 실제 프로젝트 리전과 다르면 SigV4 서명이 깨진다.
- Supabase는 path-style 주소만 받는다 (코드에서 이미 강제).
- 사진은 업로드 직후 vision 서비스가 **로컬 파일 경로로** 읽는다. 그래서 S3 백엔드에서도
  업로드 시 임시 사본을 남기고(`keep_local`), 추론이 끝나면 `discard_local`로 지운다.
  업로드 후 재다운로드하지 않으므로 왕복 지연이 없다.

## 알아둘 것

- BE는 `STT_BASE_URL`의 파이프라인/공고 API와 `VISION_BASE_URL`의 대표사진 API를 호출한다.
- `mock`은 `AdoptAI-STT`의 실제 API 스키마(`/health`, `/stt/transcribe-and-start`,
  `/pipeline/start`, `/pipeline/answer`, `/pipeline/complete`, `/notice/generate-all`)를
  흉내내며 VISION의 `POST /select-best-photo` 요청/응답도 같은 형태로 제공한다.
- `AdoptAI-VISION`에 새로 추가한 `serve.py`는 기존 `select_best_photo.py`의 추론
  로직(같은 CLIP+student+SVR 앙상블)을 그대로 재사용하되, 모델을 요청마다 다시
  로드하지 않도록 시작 시 한 번만 로드하게 감싼 것. Vision 팀 검토/테스트 전이다.

## CI/CD (GitHub Actions)

FE / BE / STT / VISION 레포 각각에 `.github/workflows/build-and-dispatch.yml`을 추가함:
main push → Docker build → GHCR push (`sha` 태그) → Infra에 `repository_dispatch`.
Infra의 `.github/workflows/deploy.yml`이 이를 받아 `deploy/versions.env`를 갱신하고
커밋 push까지 한다. **아직 아무것도 push 안 했음 — 로컬에만 있음.**

실제로 동작하려면 아래가 먼저 준비돼야 한다 (전부 GitHub 조직/레포 설정이라
직접 만들어줄 수 없음 — 사람이 해야 함):

| 항목 | 위치 | 용도 |
|---|---|---|
| `INFRA_DISPATCH_PAT` | FE/BE/STT/VISION 레포 secret (또는 org secret) | Infra 레포로 dispatch 보낼 때 인증. fine-grained PAT, `AdoptAI-Infra`에 대해 `contents:write` + `metadata:read` |
| (자동) `GITHUB_TOKEN` | 각 서비스 레포 | GHCR push용 — 별도 설정 불필요, `packages: write` permission만 있으면 됨 |

`deploy.yml`의 `update-versions` job(= versions.env 갱신 + 커밋)까지는 PAT만
있으면 바로 동작한다. 그 다음 `deploy-to-ec2` job(SSM Run Command)은 Phase 2
(Terraform으로 EC2 + IAM 만들기)가 끝나기 전까진 반드시 실패한다 — 아래가
더 필요함:

| 항목 | 용도 |
|---|---|
| `AWS_DEPLOY_ROLE_ARN` (secret) | GitHub Actions OIDC로 assume할 IAM role |
| `AWS_REGION` (variable) | 배포 대상 리전 |
| `EC2_TAG_NAME` (variable) | SSM 타겟팅용 EC2 `Name` 태그 값 |
| `/adoptai/ghcr-read-pat` (SSM Parameter, SecureString) | EC2가 GHCR에서 이미지 pull할 때 쓰는 read-only PAT |

Terraform(`terraform-plan.yml`/`terraform-apply.yml`)은 아직 안 만듦 — Terraform
모듈 자체가 없어서 지금 만들어봐야 실체가 없다. Phase 2 시작할 때 같이 진행하면 됨.
