#!/bin/sh
# CPMS 基础版容器入口：只跑 SQLite；库不存在则用镜像内种子库初始化。
set -e

DATA_DIR="${CPMS_DATA_DIR:-/app/data}"
SEED_DB="/app/seed/cpms.sqlite3"
DB_FILE="$DATA_DIR/cpms.sqlite3"
PORT="${CPMS_PORT:-8001}"

if [ "$CPMS_DB" != "sqlite" ]; then
    echo "本镜像只支持 SQLite（CPMS_DB=sqlite），当前为：$CPMS_DB" >&2
    exit 1
fi

mkdir -p "$DATA_DIR" /app/media

# 密钥：未显式传入则生成并持久化，重启后会话不失效
if [ -z "$CPMS_SECRET_KEY" ]; then
    if [ -f "$DATA_DIR/secret.key" ]; then
        CPMS_SECRET_KEY="$(cat "$DATA_DIR/secret.key")"
    else
        CPMS_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(50))')"
        printf '%s' "$CPMS_SECRET_KEY" > "$DATA_DIR/secret.key"
        chmod 600 "$DATA_DIR/secret.key"
    fi
    export CPMS_SECRET_KEY
fi

if [ ! -f "$DB_FILE" ]; then
    cp "$SEED_DB" "$DB_FILE"
    echo "已用镜像内种子库初始化 $DB_FILE"
elif [ "${CPMS_RESET:-0}" = "1" ]; then
    STAMP="$(date +%Y%m%d%H%M%S)"
    cp "$DB_FILE" "$DATA_DIR/backup-$STAMP.sqlite3"
    cp "$SEED_DB" "$DB_FILE"
    echo "已按 CPMS_RESET=1 重置，旧库备份为 backup-$STAMP.sqlite3"
fi

python manage.py migrate --noinput
python manage.py ensure_admin
python manage.py seed_docs
# 试用期起点落在数据卷（/app/data/install.json），删库不重置、删卷才重新装机
python manage.py trial_init

exec python -m waitress --host=0.0.0.0 --port="$PORT" --threads=4 cpms.wsgi:application
