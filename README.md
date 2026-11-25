# 路樹維護系統

專案基底：**PostgreSQL + Django REST API + React (Vite) + Nginx**，以 Docker Compose 部署。
架構沿用 [investment-system](https://github.com/JonnyTang1/investment-system) 與
[bitfinex-margin-funding-bot](https://github.com/JonnyTang1/bitfinex-margin-funding-bot)。

目前包含共用骨架（登入、健康檢查、版面）與資料字典中的 18 個資料表（Django models + migrations + 管理後台），業務 API 與頁面待後續加入。

## 架構

```
                      ┌─ /             → React SPA
Client ──► nginx :80 ─┼─ /api/ /admin/ → web (Django + DRF + Gunicorn) ──► db (PostgreSQL)
                      └─ /static/      → Django collectstatic
```

| 服務 | 說明 |
|---|---|
| `db` | `postgres:17-alpine`，只綁定 127.0.0.1 |
| `web` | Django API + 管理後台；啟動時自動 migrate / collectstatic / 建立管理員 |
| `nginx` | 建置 React SPA 並反向代理 Django |

## 如何開始

### 1. 準備設定

```bash
cp .env.example .env
```

至少修改 `POSTGRES_PASSWORD`、`DJANGO_SECRET_KEY`，並填入 `DJANGO_SUPERUSER_EMAIL`、`DJANGO_SUPERUSER_NAME`、`DJANGO_SUPERUSER_PASSWORD` 以自動建立管理員帳號（以 email 登入）。

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

### 2. 啟動（正式環境）

```bash
docker compose up -d --build
```

開啟 <http://localhost>。

### 開發模式

Django runserver 自動重載 + Vite HMR：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

前端：<http://localhost:5173>（Vite 會把 `/api`、`/admin`、`/static` 代理到 Django）。

### 執行測試

```bash
docker compose exec web python manage.py test
```

不使用 Docker 時，可用 SQLite 快速跑後端測試：

```bash
cd backend && pip install -r requirements.txt && DJANGO_USE_SQLITE=1 DJANGO_DEBUG=1 python manage.py test
```

## API

| 端點 | 說明 |
|---|---|
| `GET /api/health/` | 健康檢查（含資料庫連線） |
| `GET /api/csrf/` | 設定 CSRF cookie |
| `GET /api/auth/me/`、`POST /api/auth/login/ {email, password}`、`POST /api/auth/logout/` | 登入狀態（Django session） |
| `/api/tickets/…`、`/api/assignments/…`、`/api/results/…` | 問題回報、案件分派、維護結果（測試清單見 [docs/tickets_api.md](docs/tickets_api.md)） |

## 目錄結構

```
backend/
  config/           Django 設定、URL
  core/             健康檢查、登入 / 登出 API、管理後台登入導向
  accounts/         USERS（自訂使用者模型，以 email 登入）、WORKER、WORKER_AREA
  trees/            ZIPCODE、SPECIES_TRAIT、TREES
  tickets/          ISSUE_TICKET、TICKET_PHOTO、ASSIGNMENT、MAINT_RESULT、RESULT_PHOTO
  adoptions/        ADOPTION_APPLICATION、SUSPENSION、ADOPTION、CARE_LOG、LOG_PHOTO、VIOLATION
  wishes/           WISH_REQUEST
frontend/
  src/api/          API client（fetch + CSRF）
  src/components/   Layout、ErrorBoundary
  src/pages/        首頁、登入、404
  src/auth.tsx      登入狀態、RequireAuth
nginx/              SPA 建置 + 反向代理設定
```

## 新增功能

1. 後端：`python manage.py startapp <app>`，加入 `config/settings.py` 的 `INSTALLED_APPS`，並在 `config/urls.py` 掛上 `path("api/<app>/", include("<app>.urls"))`。
2. 前端：在 `src/pages/` 新增頁面，於 `src/App.tsx` 加路由（需登入的頁面以 `RequireAuth` 包起來），並在 `src/components/Layout.tsx` 的 `NAV_ITEMS` 加選單。
