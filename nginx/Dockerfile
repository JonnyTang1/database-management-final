# Build context: repository root (see docker-compose.yml)

# ---------- Stage 1: build the React SPA ----------
FROM node:22-alpine AS frontend-build

WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./

# 後端業務 API 尚未完成時保持 1（前端用內建 mock 資料）；完成後改為 0 走真正的 API
ARG VITE_USE_MOCK=1
ENV VITE_USE_MOCK=${VITE_USE_MOCK}
RUN npm run build

# ---------- Stage 2: nginx serving the SPA + proxying Django ----------
FROM nginx:1.27-alpine

COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=frontend-build /frontend/dist /usr/share/nginx/html

EXPOSE 80
