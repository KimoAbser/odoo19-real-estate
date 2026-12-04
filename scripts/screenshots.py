"""Capture screenshots of the demo system (used by the 'screenshots' workflow).

Usage: python scripts/screenshots.py OUTPUT_DIR [BASE_URL]
"""
import json
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(sys.argv[1])
BASE = sys.argv[2] if len(sys.argv) > 2 else "http://localhost:8069"
DB = "realestate"
OUT.mkdir(parents=True, exist_ok=True)
failures = []


def rpc(page, model, method, args, kwargs=None):
    response = page.request.post(
        f"{BASE}/web/dataset/call_kw/{model}/{method}",
        data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": {
            "model": model, "method": method, "args": args, "kwargs": kwargs or {}}}),
        headers={"Content-Type": "application/json"},
    )
    body = response.json()
    if "error" in body:
        raise RuntimeError(body["error"]["data"]["message"])
    return body["result"]


def login(browser, user):
    context = browser.new_context(viewport={"width": 1600, "height": 900}, device_scale_factor=2)
    page = context.new_page()
    page.goto(f"{BASE}/web/login?db={DB}")
    page.fill("input[name=login]", f"{user}@demo")
    page.fill("input[name=password]", "demo")
    page.click("button[type=submit]")
    page.wait_for_selector(".o_navbar", timeout=60000)
    return page


def shot(page, name, url, wait, after=None):
    try:
        page.goto(f"{BASE}/odoo/{url}")
        page.wait_for_selector(wait, timeout=60000)
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(1500)
        if after:
            after(page)
            page.wait_for_timeout(1500)
        page.screenshot(path=str(OUT / f"{name}.png"))
        print("ok", name)
    except Exception as error:  # keep going, report at the end
        failures.append(name)
        print("FAILED", name, error)


def pdf(page, name, report, record_id):
    try:
        response = page.request.get(f"{BASE}/report/pdf/{report}/{record_id}")
        assert response.ok and response.body()[:4] == b"%PDF", response.status
        path = OUT / f"{name}.pdf"
        path.write_bytes(response.body())
        subprocess.run(["pdftoppm", "-png", "-r", "110", "-f", "1", "-l", "2",
                        str(path), str(OUT / name)], check=True)
        print("ok", name)
    except Exception as error:
        failures.append(name)
        print("FAILED", name, error)


def click_overdue(page):
    page.click(".o_searchview_dropdown_toggler")
    page.click(".o_filter_menu >> text=Overdue")
    page.keyboard.press("Escape")


with sync_playwright() as p:
    browser = p.chromium.launch()

    manager = login(browser, "manager")
    shot(manager, "01-dashboard", "action-re_report.action_re_dashboard", ".o_re_dashboard .o_re_card")
    shot(manager, "02-units", "action-re_base.action_re_unit", ".o_kanban_view, .o_list_view")
    shot(manager, "03-reservations", "action-re_sale.action_re_reservation", ".o_list_view, .o_kanban_view")

    accountant = login(browser, "accountant")
    contracts = rpc(accountant, "re.contract", "search_read",
                    [[("state", "=", "active"), ("plan_id.installment_count", ">", 8)]],
                    {"fields": ["name"], "limit": 1, "order": "id"})
    if contracts:
        contract_id = contracts[0]["id"]
        shot(accountant, "04-contract", f"action-re_sale.action_re_contract/{contract_id}", ".o_form_view")
        pdf(accountant, "07-contract-pdf", "re_report.report_contract", contract_id)
        partner = rpc(accountant, "re.contract", "read", [[contract_id]], {"fields": ["partner_id"]})
        pdf(accountant, "08-statement-pdf", "re_report.report_statement", partner[0]["partner_id"][0])
    reservations = rpc(accountant, "re.reservation", "search_read", [[]],
                       {"fields": ["name"], "limit": 1, "order": "id"})
    if reservations:
        pdf(accountant, "09-reservation-pdf", "re_report.report_reservation", reservations[0]["id"])
    shot(accountant, "06-overdue", "action-re_finance.action_re_installment", ".o_list_view", click_overdue)

    engineer = login(browser, "engineer")
    handovers = rpc(engineer, "re.handover", "search_read", [[("state", "=", "scheduled")]],
                    {"fields": ["name"], "limit": 1})
    if handovers:
        shot(engineer, "05-handover", f"action-re_finance.action_re_handover/{handovers[0]['id']}", ".o_form_view")
    browser.close()

print("failed:", failures)
