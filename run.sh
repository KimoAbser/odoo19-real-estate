#!/usr/bin/env bash
# Install (first time) and start the system with demo data. Linux / macOS.
set -euo pipefail
cd "$(dirname "$0")"
DB=realestate
if [ -f .env ]; then set -a; . ./.env; set +a; fi
PORT="${ODOO_PORT:-8069}"
mkdir -p logs
: > logs/install.log

install() {
    docker compose run --rm -T odoo odoo -d "$DB" --stop-after-init "$@" >> logs/install.log 2>&1
}
fail() {
    echo "FAILED. Last lines of logs/install.log:"
    tail -n 40 logs/install.log
    exit 1
}

echo "[1/5] Starting PostgreSQL (the first run downloads the images)"
docker compose pull --policy missing
docker compose up -d --wait db
docker compose stop odoo > /dev/null 2>&1 || true
echo "[2/5] Installing accounting and the Arabic language"
install -i account --load-language=ar_001 || fail
echo "[3/5] Installing the real estate modules"
install -i re_report || fail
echo "[4/5] Creating the demo data"
install -i re_demo || echo "WARNING: demo data failed (see logs/install.log). Starting without it."
echo "[5/5] Starting Odoo"
docker compose up -d odoo
echo "Open http://localhost:$PORT   (admin / admin)"
