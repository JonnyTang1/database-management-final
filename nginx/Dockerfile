# Build context: repository root (see docker-compose.yml)

# ---------- Stage 1: build the React SPA ----------
FROM node:22-alpine AS frontend-build

WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./

# 0（預設）連接 Django 後端；設為 1 時改用前端內建的 mock 資料，可在沒有後端時單獨展示
ARG VITE_USE_MOCK=0
ENV VITE_USE_MOCK=${VITE_USE_MOCK}
RUN npm run build

# ---------- Stage 2: nginx serving the SPA + proxying Django ----------
FROM nginx:1.27-alpine

COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=frontend-build /frontend/dist /usr/share/nginx/html

EXPOSE 80
