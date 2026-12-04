# Odoo 19 Real Estate Development Management

Sales, collection and handover management for property developers selling units
on installment plans. Built for Odoo 19 Community, with an English interface
and bilingual (Arabic / English) printed documents.

> Portfolio project. All demo companies, people, projects and figures are fictional.

## Business flow

```
Project > Building > Unit
Reservation  (submit > manager approval, expires automatically)
  > Sale contract  (payment plan, discount approval matrix)
      > Installment schedule > invoices > payments > reminders and overdue follow-up
      > Handover with checklist (blocked while installments are overdue)
      > Closed once delivered and fully paid
  > or Cancellation  (approval > accounting settlement: credit notes, penalty, refund amount)
```

## Features

- Bulk unit generation with floor-based pricing and unit status tracking.
- One active reservation per unit, enforced by a database index.
- Payment plans: down payment, periodic installments, delivery payment. The
  schedule always adds up to the contract price.
- Discount approval: up to 5% automatic, up to 10% sales manager, above that
  general manager. All limits are configurable.
- Customer invoices and payments through standard Odoo accounting.
- Rescheduling of uninvoiced installments, email reminders, overdue activities.
- Cancellation settlement with configurable penalty.
- Bilingual (Arabic / English) sale contract with QR code, reservation form and
  customer statement.
- Excel reports: overdue aging and unit status.
- OWL dashboard for managers and accountants.
- Role-based access with record rules; workflow fields cannot be written directly.

## Modules

| Module | Content |
|---|---|
| `re_base` | Projects, buildings, units, roles and settings |
| `re_sale` | Payment plans, reservations, contracts, approvals |
| `re_finance` | Installments, invoicing, handover, cancellation |
| `re_report` | PDF documents, Excel reports, dashboard |
| `re_demo` | Fictional demo data created by running the real workflows |

## Quick start (Docker)

Requirement: Docker Desktop, or Docker Engine with the Compose plugin.

| Task | Windows | Linux / macOS |
|---|---|---|
| Install and start | `run.bat` | `./run.sh` |
| Run the tests | `test.bat` | `./test.sh` |
| Apply code changes | `update.bat` | see below |
| Stop | `stop.bat` | `docker compose stop` |
| Delete the local database | `reset.bat` | `docker compose down -v` |

Open <http://localhost:8069> and sign in with `admin` / `admin`.
To use another port, create a `.env` file containing `ODOO_PORT=8070`.

On Linux or macOS, apply code changes with:

```bash
docker compose stop odoo
docker compose run --rm odoo odoo -d realestate -u re_base,re_sale,re_finance,re_report --stop-after-init
docker compose up -d odoo
```

### Demo users (password `demo`)

| Login | Role |
|---|---|
| `sales@demo`, `sales2@demo` | Salesperson |
| `manager@demo` | Sales manager |
| `accountant@demo` | Accountant |
| `engineer@demo` | Handover engineer |
| `gm@demo` | General manager |

**Install `re_demo` on a demo database only.** It renames the main company, may
change its currency to EGP and creates users with a public password. The Docker
setup is meant for local demos, not production.

## Installing without Docker

Add `addons/` to the Odoo 19 `addons_path`. Install `account` first (so that a
chart of accounts is loaded), then `re_report`.

## Tests

52 automated tests cover the unit, reservation and contract workflows, approval
rules, installment calculation, invoicing, cancellation, handover, reports and
demo data. `test.sh` runs them on a throwaway database, and the same script is
used by the GitHub Actions workflow.

## Scope of version 1

Not included: rentals, broker commissions, customer portal, post-dated cheques,
electronic invoicing. Installment and penalty invoices carry no taxes. A refund
due after a cancellation is shown on the settlement; the refund payment itself is
recorded by the accountant. The cancellation penalty never exceeds the amount
already paid.

The modules depend only on Community modules (`base`, `mail`, `account`, `web`),
so no Enterprise code is required. They have not been tested on Odoo Enterprise.
Odoo Online (SaaS) does not accept custom modules.

## License

OPL-1. Copyright (c) 2026 Karim Osama. See [LICENSE](LICENSE).
