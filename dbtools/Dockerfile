# 備份 / 還原工具：PostgreSQL 17 用戶端 + MongoDB Database Tools（取自 mongo:8，與資料庫版本一致）
# 由 docker compose run --rm backup / restore 使用，見 docker-compose.yml
FROM mongo:8 AS mongo

FROM postgres:17
COPY --from=mongo /usr/bin/mongodump /usr/bin/mongorestore /usr/local/bin/
COPY dbtools.sh /usr/local/bin/dbtools
RUN chmod +x /usr/local/bin/dbtools
ENTRYPOINT ["dbtools"]
