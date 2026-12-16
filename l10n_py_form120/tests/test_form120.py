# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from datetime import date

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestForm120(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.ref("base.main_company")
        cls.country_py = cls.env.ref("base.py")
        cls.company.write(
            {
                "country_id": cls.country_py.id,
                "account_fiscal_country_id": cls.country_py.id,
            }
        )
        if cls.company.chart_template != "py":
            cls.env["account.chart.template"].try_loading(
                "py", cls.company, install_demo=False
            )
        cls.income = cls.env["account.account"].search(
            [
                ("company_ids", "in", cls.company.id),
                ("account_type", "=", "income"),
            ],
            limit=1,
        )
        cls.expense = cls.env["account.account"].search(
            [
                ("company_ids", "in", cls.company.id),
                ("account_type", "=", "expense"),
            ],
            limit=1,
        )
        cls.sale_journal = cls.env["account.journal"].create(
            {
                "name": "Ventas F120",
                "type": "sale",
                "code": "VF12",
                "company_id": cls.company.id,
                "l10n_latam_use_documents": False,
            }
        )
        cls.purchase_journal = cls.env["account.journal"].create(
            {
                "name": "Compras F120",
                "type": "purchase",
                "code": "CF12",
                "company_id": cls.company.id,
                "l10n_latam_use_documents": False,
            }
        )
        cls.customer = cls.env["res.partner"].create(
            {"name": "Cliente F120", "country_id": cls.country_py.id}
        )
        cls.supplier = cls.env["res.partner"].create(
            {"name": "Proveedor F120", "country_id": cls.country_py.id}
        )
        cls.tax_10 = cls._tax("IVA 10 F120", 10, "sale", "1")
        cls.tax_5 = cls._tax("IVA 5 F120", 5, "sale", "1")
        cls.tax_exento = cls._tax("Exento F120", 0, "sale", "3")
        cls.tax_exonerado = cls._tax("Exonerado F120", 0, "sale", "2")
        cls.tax_10_purchase = cls._tax("IVA 10 compras F120", 10, "purchase", "1")
        cls.tax_5_purchase = cls._tax("IVA 5 compras F120", 5, "purchase", "1")
        cls.period = date(2031, 4, 15)

    @classmethod
    def _tax(cls, name, amount, type_tax_use, affectation):
        return cls.env["account.tax"].create(
            {
                "name": name,
                "amount": amount,
                "amount_type": "percent",
                "type_tax_use": type_tax_use,
                "l10n_py_iva_affectation": affectation,
                "company_id": cls.company.id,
            }
        )

    def _invoice(
        self, move_type, tax, price, invoice_date=None, post=True, partner=None
    ):
        sale = move_type in ("out_invoice", "out_refund")
        move = self.env["account.move"].create(
            {
                "move_type": move_type,
                "partner_id": (
                    partner or (self.customer if sale else self.supplier)
                ).id,
                "journal_id": (self.sale_journal if sale else self.purchase_journal).id,
                "invoice_date": invoice_date or self.period,
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "Linea F120",
                            "quantity": 1,
                            "price_unit": price,
                            "tax_ids": [(6, 0, [tax.id])],
                            "account_id": (self.income if sale else self.expense).id,
                        },
                    )
                ],
            }
        )
        if post:
            move.action_post()
        return move

    def _form(self, month="4", year=2031):
        return self.env["l10n_py.form120"].create(
            {"company_id": self.company.id, "year": year, "month": month}
        )

    def test_period_totals_include_credit_notes_and_skip_the_rest(self):
        self._invoice("out_invoice", self.tax_10, 100000)
        self._invoice("out_refund", self.tax_10, 40000)
        self._invoice("out_invoice", self.tax_5, 200000)
        self._invoice("out_invoice", self.tax_exento, 50000)
        self._invoice("out_invoice", self.tax_exonerado, 30000)
        self._invoice("in_invoice", self.tax_10_purchase, 110000)
        self._invoice("in_refund", self.tax_10_purchase, 10000)
        self._invoice("in_invoice", self.tax_5_purchase, 40000)
        self._invoice("out_invoice", self.tax_10, 999999, post=False)
        self._invoice("out_invoice", self.tax_10, 70000, invoice_date=date(2031, 5, 2))

        form = self._form()
        self.assertEqual(form.sale_base_10, 60000)
        self.assertEqual(form.sale_tax_10, 6000)
        self.assertEqual(form.sale_base_5, 200000)
        self.assertEqual(form.sale_tax_5, 10000)
        self.assertEqual(form.sale_base_exento, 50000)
        self.assertEqual(form.sale_base_exonerado, 30000)
        self.assertEqual(form.purchase_base_10, 100000)
        self.assertEqual(form.purchase_tax_10, 10000)
        self.assertEqual(form.purchase_base_5, 40000)
        self.assertEqual(form.purchase_tax_5, 2000)

        may = self._form(month="5")
        self.assertEqual(may.sale_base_10, 70000)
        self.assertEqual(may.sale_tax_10, 7000)
        self.assertEqual(may.sale_base_5, 0)

    def test_recompute_includes_an_invoice_posted_later(self):
        form = self._form()
        self.assertEqual(form.sale_base_10, 0)
        self._invoice("out_invoice", self.tax_10, 80000)
        form.action_compute()
        self.assertEqual(form.sale_base_10, 80000)
        self.assertEqual(form.sale_tax_10, 8000)

    def test_withholding_posts_and_feeds_the_settlement(self):
        invoice = self._invoice("out_invoice", self.tax_10, 100000)
        certificate = self.env["l10n_py.iva.withholding"].create(
            {
                "number": "RET-2031-0001",
                "partner_id": self.customer.id,
                "date": self.period,
                "amount": 3000,
                "invoice_id": invoice.id,
                "company_id": self.company.id,
            }
        )
        draft = self.env["l10n_py.iva.withholding"].create(
            {
                "number": "RET-2031-0002",
                "partner_id": self.customer.id,
                "date": self.period,
                "amount": 999,
                "company_id": self.company.id,
            }
        )
        certificate.action_post()
        self.assertEqual(certificate.state, "posted")
        self.assertEqual(certificate.move_id.state, "posted")
        self.assertEqual(invoice.amount_residual, 107000)

        form = self._form(month="3")
        form.opening_balance = 1000
        self.assertEqual(form.withholding_amount, 0)
        self.assertEqual(form.previous_balance, 1000)
        self.assertEqual(form.tax_to_pay, 0)
        self.assertEqual(form.balance_in_favor, 1000)

        april = self._form()
        self.assertEqual(april.withholding_amount, 3000)
        self.assertEqual(april.sale_tax_10, 10000)
        self.assertEqual(april.previous_balance, 1000)
        self.assertEqual(april.tax_to_pay, 6000)
        self.assertEqual(april.balance_in_favor, 0)
        self.assertEqual(april.withholding_count, 2)
        self.assertFalse(draft.move_id)

        certificate.action_draft()
        april.action_compute()
        self.assertEqual(april.withholding_amount, 0)
        self.assertEqual(invoice.amount_residual, 110000)

        with mute_logger("odoo.sql_db"), self.assertRaises(ValidationError):
            self.env["l10n_py.iva.withholding"].create(
                {
                    "number": "RET-2031-0002",
                    "partner_id": self.customer.id,
                    "date": self.period,
                    "amount": 100,
                    "company_id": self.company.id,
                }
            )

    def test_balance_in_favor_carries_to_the_next_month(self):
        self._invoice(
            "in_invoice",
            self.tax_10_purchase,
            100000,
            invoice_date=date(2031, 6, 15),
        )
        june = self._form(month="6")
        self.assertEqual(june.purchase_tax_10, 10000)
        self.assertEqual(june.tax_to_pay, 0)
        self.assertEqual(june.balance_in_favor, 10000)
        july = self._form(month="7")
        self.assertEqual(july.previous_balance, 10000)
        self.assertEqual(july.balance_in_favor, 10000)
        self.assertEqual(july.tax_to_pay, 0)

    def test_exports_and_imports_leave_the_local_bases(self):
        abroad = self.env.ref("base.ar")
        foreign_customer = self.env["res.partner"].create(
            {"name": "Cliente exterior F120", "country_id": abroad.id}
        )
        foreign_supplier = self.env["res.partner"].create(
            {"name": "Proveedor exterior F120", "country_id": abroad.id}
        )
        when = date(2031, 8, 10)
        self._invoice(
            "out_invoice",
            self.tax_exento,
            40000,
            when,
            partner=foreign_customer,
        )
        self._invoice("out_invoice", self.tax_exento, 15000, when)
        self._invoice(
            "out_invoice",
            self.tax_exonerado,
            20000,
            when,
            partner=foreign_customer,
        )
        self._invoice(
            "in_invoice",
            self.tax_10_purchase,
            100000,
            when,
            partner=foreign_supplier,
        )
        self._invoice("in_invoice", self.tax_10_purchase, 50000, when)

        form = self._form(month="8")
        self.assertEqual(form.sale_base_export, 60000)
        self.assertEqual(form.sale_base_exento, 15000)
        self.assertEqual(form.sale_base_exonerado, 0)
        self.assertEqual(form.purchase_base_import_10, 100000)
        self.assertEqual(form.purchase_tax_import_10, 10000)
        self.assertEqual(form.purchase_base_10, 50000)
        self.assertEqual(form.purchase_tax_10, 5000)
        self.assertEqual(form.balance_in_favor, 15000)

    def test_duplicate_period_is_rejected(self):
        self._form()
        with mute_logger("odoo.sql_db"), self.assertRaises(ValidationError):
            self._form()

    def test_payment_guide_posts_the_total(self):
        self._invoice(
            "out_invoice",
            self.tax_10,
            100000,
            invoice_date=date(2031, 9, 10),
        )
        form = self._form(month="9")
        self.assertEqual(form.tax_to_pay, 10000)
        bank = self.env["account.account"].search(
            [
                ("company_ids", "in", self.company.id),
                ("account_type", "=", "asset_cash"),
            ],
            limit=1,
        )
        journal = self.env["account.journal"].create(
            {
                "name": "Banco F120",
                "type": "bank",
                "code": "BF12",
                "company_id": self.company.id,
                "default_account_id": bank.id,
            }
        )
        guide = self.env["l10n_py.iva.payment"].create(
            {
                "number": "GP-2031-0001",
                "form120_id": form.id,
                "date": date(2031, 9, 20),
                "amount": form.tax_to_pay,
                "journal_id": journal.id,
                "company_id": self.company.id,
            }
        )
        guide.action_post()
        self.assertEqual(guide.state, "posted")
        debit = guide.move_id.line_ids.filtered("debit")
        credit = guide.move_id.line_ids.filtered("credit")
        self.assertEqual(debit.account_id.code, "2.01.03.01.02")
        self.assertEqual(debit.debit, 10000)
        self.assertEqual(credit.account_id, bank)
        self.assertEqual(form.payment_count, 1)
        with self.assertRaises(UserError):
            guide.write({"amount": 1})

        guide.action_draft()
        self.assertEqual(guide.state, "draft")
        self.assertFalse(guide.move_id)

        with mute_logger("odoo.sql_db"), self.assertRaises(ValidationError):
            self.env["l10n_py.iva.payment"].create(
                {
                    "number": "GP-2031-0001",
                    "form120_id": form.id,
                    "date": date(2031, 9, 21),
                    "amount": 10000,
                    "journal_id": journal.id,
                    "company_id": self.company.id,
                }
            )
        with mute_logger("odoo.sql_db"), self.assertRaises(ValidationError):
            self.env["l10n_py.iva.payment"].create(
                {
                    "number": "GP-2031-0002",
                    "form120_id": form.id,
                    "date": date(2031, 9, 22),
                    "amount": 10000,
                    "journal_id": journal.id,
                    "company_id": self.company.id,
                }
            )
        self.assertEqual(
            form.action_view_payments()["res_model"], "l10n_py.iva.payment"
        )

    def test_year_boundary_invalid_year_and_zero_amounts(self):
        december = self._form(month="12", year=2030)
        december.opening_balance = 4000
        january = self._form(month="1", year=2031)
        december.action_compute()
        self.assertEqual(january.previous_balance, 4000)
        self.assertTrue(january.has_previous)
        self.assertEqual(
            january.action_view_withholdings()["res_model"], "l10n_py.iva.withholding"
        )
        with self.assertRaises(ValidationError):
            self._form(month="2", year=1999)
        with self.assertRaises(ValidationError):
            self.env["l10n_py.iva.withholding"].create(
                {
                    "number": "RET-ZERO",
                    "partner_id": self.customer.id,
                    "date": self.period,
                    "amount": 0,
                    "company_id": self.company.id,
                }
            )
