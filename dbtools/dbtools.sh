#!/bin/sh
# 備份 / 還原 PostgreSQL、MongoDB 與上傳的圖片。
#   docker compose run --rm backup    → dbtools backup
#   docker compose run --rm restore   → dbtools restore
set -e

DIR=/backup
PG_FILE=$DIR/trees.dump
MONGO_FILE=$DIR/mongo.archive.gz
MEDIA_FILE=$DIR/media.tar.gz
MONGO_URI="mongodb://${MONGO_USER}:${MONGO_PASSWORD}@mongo:27017/?authSource=admin"

export PGHOST=db PGPORT=5432 PGUSER="$POSTGRES_USER" PGPASSWORD="$POSTGRES_PASSWORD" PGDATABASE="$POSTGRES_DB"

case "$1" in
  backup)
    echo "[1/3] 備份 PostgreSQL → backup/trees.dump"
    pg_dump -Fc -f "$PG_FILE.tmp"
    mv "$PG_FILE.tmp" "$PG_FILE"

    echo "[2/3] 備份 MongoDB → backup/mongo.archive.gz"
    mongodump --quiet --uri="$MONGO_URI" --db="${MONGO_DB:-trees}" --gzip --archive="$MONGO_FILE.tmp"
    mv "$MONGO_FILE.tmp" "$MONGO_FILE"

    echo "[3/3] 備份上傳的圖片 → backup/media.tar.gz"
    tar -czf "$MEDIA_FILE.tmp" -C /media .
    mv "$MEDIA_FILE.tmp" "$MEDIA_FILE"

    chmod 644 "$PG_FILE" "$MONGO_FILE" "$MEDIA_FILE"
    # 容器以 root 執行；把檔案擁有者改成主機上 backup 資料夾的擁有者，之後才能用一般帳號覆寫、刪除或 git pull
    chown "$(stat -c %u:%g "$DIR")" "$PG_FILE" "$MONGO_FILE" "$MEDIA_FILE"
    ls -lh "$PG_FILE" "$MONGO_FILE" "$MEDIA_FILE"
    echo "備份完成。"
    ;;

  restore)
    for f in "$PG_FILE" "$MONGO_FILE"; do
      [ -f "$f" ] || { echo "找不到備份檔 backup/$(basename "$f")，請確認 backup 資料夾。" >&2; exit 1; }
    done

    echo "[1/3] 還原 PostgreSQL ← backup/trees.dump（資料量大時需數分鐘）"
    pg_restore --clean --if-exists --no-owner --no-privileges -d "$PGDATABASE" "$PG_FILE"

    echo "[2/3] 還原 MongoDB ← backup/mongo.archive.gz"
    mongorestore --quiet --uri="$MONGO_URI" --drop --gzip --archive="$MONGO_FILE"

    if [ -f "$MEDIA_FILE" ]; then
      echo "[3/3] 還原上傳的圖片 ← backup/media.tar.gz"
      tar -xzf "$MEDIA_FILE" -C /media
    else
      echo "[3/3] 沒有 backup/media.tar.gz，略過圖片"
    fi
    echo "還原完成。"
    ;;

  *)
    echo "用法：docker compose run --rm backup | restore" >&2
    exit 1
    ;;
esac
