# 路樹維護系統

## 專案簡介

以紐約市行道樹為資料的路樹維護管理系統，提供三種角色使用：

- **一般使用者**：查詢路樹、回報路樹問題、申請認養並提交維護日誌、提出種樹許願
- **維護人員**：設定服務範圍、接收管理員分派的案件、回報維護結果
- **管理員**：審核與分派案件、檢查維護結果、審核認養與許願、管理使用者與路樹資料

使用技術：PostgreSQL（主要資料）、MongoDB（使用者行為紀錄）、Django REST Framework（後端）、React（前端）、Nginx，全部以 Docker Compose 一鍵啟動。

系統設計、資料字典與資料來源等詳細說明請見期末報告。

---

## 安裝說明

### 步驟 0：安裝必要軟體

只需要以下兩個軟體，**不需要**另外安裝 Python、Node.js、PostgreSQL 或 MongoDB：

| 軟體 | 下載 |
|---|---|
| Git | <https://git-scm.com/downloads> |
| Docker Desktop（Windows / macOS）或 Docker Engine（Linux） | <https://www.docker.com/products/docker-desktop/> |

安裝完成後**先開啟 Docker Desktop**，等它顯示 Engine running，再打開終端機（Windows 請用 PowerShell）確認：

```bash
docker compose version
```

有顯示版本號（v2 以上）即可。

### 步驟 1：下載專案

```bash
git clone https://github.com/JonnyTang1/database-management-final.git
```

```bash
cd database-management-final
```

### 步驟 2：建立設定檔

macOS / Linux：

```bash
cp .env.example .env
```

Windows（PowerShell）：

```bash
copy .env.example .env
```

設定檔不需要修改，直接使用預設值即可。

### 步驟 3：啟動系統

```bash
docker compose up -d --build
```

第一次執行需要下載與建置映像檔，約需 5～10 分鐘。完成後確認四個服務都在執行：

```bash
docker compose ps
```

`db`、`mongo`、`web`、`nginx` 四個服務的狀態都是 `Up`（`db`、`mongo`、`web` 會顯示 `healthy`）即代表啟動成功。

### 步驟 4：匯入資料

剛啟動時資料庫是空的，請擇一匯入資料：

#### 方式 A：還原資料庫備份檔（推薦，完整資料）

備份檔放在 `backup/` 資料夾（`trees.dump` 為 PostgreSQL，`mongo.archive.gz` 為 MongoDB）。在專案資料夾依序執行以下四行指令（Windows / macOS / Linux 皆相同）：

```bash
docker compose cp backup/trees.dump db:/tmp/trees.dump
```

```bash
docker compose exec db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner /tmp/trees.dump'
```

```bash
docker compose cp backup/mongo.archive.gz mongo:/tmp/mongo.archive.gz
```

```bash
docker compose exec mongo sh -c 'mongorestore -u "$MONGO_INITDB_ROOT_USERNAME" -p "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin --drop --gzip --archive=/tmp/mongo.archive.gz'
```

指令執行完沒有出現 `error` 即完成（資料量較大，需等待數分鐘）。

#### 方式 B：載入小型示範資料（約 10 秒）

只想快速試用時，可載入 25 棵路樹、8 個帳號的示範資料：

```bash
docker compose exec web python manage.py seed_demo
```

### 步驟 5：開啟系統

用瀏覽器開啟 <http://localhost>，以下方「示範帳號」登入即可使用。

> 地圖底圖來自 OpenStreetMap，電腦需要能連上網路才會顯示。

### 停止與重新啟動

```bash
docker compose stop
```

```bash
docker compose start
```

資料會保留在 Docker 的資料卷中。若要**刪除所有資料**、回到剛安裝的狀態：

```bash
docker compose down -v
```

---

## 示範帳號

所有帳號的密碼皆為 **`demo1234`**。

| 角色 | 方式 A（備份檔） | 方式 B（示範資料） |
|---|---|---|
| 管理員 | `admin@example.com` | `admin@example.com` |
| 維護人員 | `maintain@example.com` | `zhihao@example.com` |
| 一般使用者 | `user@example.com` | `ming@example.com` |

---

## 簡短教學

以下示範一件路樹問題從「民眾回報」到「結案」的流程。

### 1. 一般使用者：回報路樹問題、申請認養

1. 以**一般使用者**登入，點上方選單的「**路樹查詢**」。
2. 地圖上的每個圓點是一棵路樹（綠色 = 開放認養、藍色 = 已有認養人、空心灰色 = 未開放認養）。路樹在地圖放大到街道層級後才會顯示，也可以在搜尋框輸入地址或路樹編號。
3. 點選一棵路樹，按「**回報問題**」，選擇問題類型、填寫問題概述（可上傳照片）後送出。
4. 點選一棵**綠色**的路樹，按「**申請認養**」。
5. 回報的進度可在「**我的案件**」查詢，認養申請可在「**我的認養**」查詢。

### 2. 管理員：受理並分派案件

1. 登出後以**管理員**登入，點「**管理 → 案件管理**」。左側側欄切換審核類別，並顯示各類待處理件數。
2. 在「**問題案件**」中找到剛才回報的案件，按「**受理**」，接著選擇維護人員與完成期限，按「**確認分派**」。
3. 在「**認養申請**」中核准或駁回剛才的認養申請。

### 3. 維護人員：回報處理結果

1. 以**維護人員**登入，點「**待辦工作**」，列出管理員分派給自己的案件。
2. 選一件案件按「**回報處理結果**」，填寫維護日期、處理內容（可上傳照片）後送出。

### 4. 管理員：檢查結果並結案

1. 以**管理員**登入，在「**管理 → 案件管理**」左側選「**維護結果**」。
2. 在剛才回報的結果按「**檢查**」，選擇「通過」即結案；不符合時選擇「需補件」，維護人員會收到補件要求。
3. 回到一般使用者的「**我的案件**」，可看到案件狀態已更新。

其他功能（種樹許願、維護日誌與積分、停權管理、使用者與路樹管理、維護範圍設定）都可從上方選單進入。

---

## 常見問題

**Q1. 執行 `docker compose` 出現 `Cannot connect to the Docker daemon` 或 `pipe/docker_engine` 錯誤**

Docker Desktop 尚未啟動。請先開啟 Docker Desktop，等待 Engine running 後再執行。

**Q2. 啟動時出現 `port is already allocated` 或 `address already in use`**

電腦上已有其他程式使用相同的連接埠（常見是本機已安裝 PostgreSQL 佔用 5432）。編輯 `.env`，依錯誤訊息中的連接埠修改對應設定，再重新執行 `docker compose up -d`：

| 被佔用的連接埠 | 修改 `.env` |
|---|---|
| 5432 | `POSTGRES_EXPOSE_PORT=5433` |
| 27017 | `MONGO_EXPOSE_PORT=27018` |
| 80 | `NGINX_HTTP_PORT=8080`，並把 `DJANGO_CSRF_TRUSTED_ORIGINS` 改為 `http://localhost:8080,http://127.0.0.1:8080`；之後改用 <http://localhost:8080> 開啟 |

**Q3. 登入時一直顯示失敗**

請確認已完成「步驟 4：匯入資料」，並依所選的匯入方式使用對應的示範帳號。

**Q4. 網頁打不開或顯示 502**

`web` 服務剛啟動時需要約半分鐘初始化資料庫，請稍候重新整理。若仍無法開啟，可用以下指令查看錯誤訊息：

```bash
docker compose logs web
```

---

## 更新備份檔（組員使用）

在已匯入完整資料的環境中執行，會覆寫 `backup/` 中的備份檔：

```bash
docker compose exec db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/trees.dump'
```

```bash
docker compose cp db:/tmp/trees.dump backup/trees.dump
```

```bash
docker compose exec mongo sh -c 'mongodump -u "$MONGO_INITDB_ROOT_USERNAME" -p "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin --db trees --gzip --archive=/tmp/mongo.archive.gz'
```

```bash
docker compose cp mongo:/tmp/mongo.archive.gz backup/mongo.archive.gz
```

GitHub 單一檔案上限為 100 MB，超過時請改用 Git LFS 或分割檔案。
