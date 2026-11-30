#!/usr/bin/env bash
# Run the automated tests on a separate, throwaway database. Used by CI too.
set -uo pipefail
cd "$(dirname "$0")"
DB=realestate_test
LOG=logs/test.log
mkdir -p logs
: > "$LOG"

step() {
    echo "== $1"
    shift
    docker compose run --rm -T odoo odoo -d "$DB" --stop-after-init "$@" 2>&1 | tee -a "$LOG"
    return "${PIPESTATUS[0]}"
}

docker compose pull --policy missing || exit 1
docker compose up -d --wait db || exit 1
docker compose exec -T db dropdb -U odoo --if-exists --force "$DB" || exit 1

step "Install accounting" -i account || exit 1
rc=0
step "Install and test the modules" -i re_report --test-enable \
    --test-tags /re_base,/re_sale,/re_finance,/re_report || rc=1
step "Install and test the demo data" -i re_demo --test-enable --test-tags /re_demo || rc=1

echo
echo "== Summary"
grep -E "error\(s\) of [0-9]+ tests when loading" "$LOG" || { echo "No test summary found."; rc=1; }
if grep -qE "of 0 tests when loading" "$LOG"; then
    echo "A step ran zero tests."
    rc=1
fi
if [ "$rc" -eq 0 ]; then echo "ALL TESTS PASSED"; else echo "TESTS FAILED - see $LOG"; fi
exit "$rc"
