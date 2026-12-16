# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

{
    "name": "Paraguay - Form 120",
    "version": "19.0.1.0.0",
    "category": "Accounting/Localizations",
    "summary": "Monthly VAT figures (Form 120) from invoices",
    "author": "Tiago Chaves, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/l10n-paraguay",
    "license": "LGPL-3",
    "development_status": "Beta",
    "depends": [
        "account",
        "l10n_py_account",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/l10n_py_form120_security.xml",
        "views/l10n_py_form120_views.xml",
        "views/l10n_py_iva_withholding_views.xml",
        "views/l10n_py_iva_payment_views.xml",
        "views/l10n_py_form120_menu.xml",
    ],
    "installable": True,
    "application": False,
}
