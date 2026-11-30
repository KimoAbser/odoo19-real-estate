{
    "name": "Real Estate - Reports and Dashboard",
    "version": "19.0.1.0.0",
    "category": "Real Estate",
    "summary": "Bilingual contract, customer statement, Excel reports and dashboard",
    "author": "Karim Osama",
    "license": "OPL-1",
    "depends": ["re_finance", "web"],
    "data": [
        "security/ir.model.access.csv",
        "report/report_common.xml",
        "report/report_reservation.xml",
        "report/report_contract.xml",
        "report/report_statement.xml",
        "report/report_actions.xml",
        "wizard/excel_report_views.xml",
        "views/dashboard_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "re_report/static/src/dashboard/dashboard.js",
            "re_report/static/src/dashboard/dashboard.xml",
            "re_report/static/src/dashboard/dashboard.scss",
        ],
    },
    "installable": True,
}
