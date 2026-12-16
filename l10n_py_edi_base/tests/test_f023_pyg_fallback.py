from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install", "l10n_py")
class TestF023PygFallback(TransactionCase):
    """PYG invoices without a rate must not transmit F023 = 0."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.country_py = cls.env.ref("base.py")
        cls.env.company.write(
            {
                "country_id": cls.country_py.id,
                "account_fiscal_country_id": cls.country_py.id,
            }
        )
        cls.tax_group = cls.env["account.tax.group"].create(
            {"name": "Exento F023", "country_id": cls.country_py.id}
        )
        cls.tax = cls.env["account.tax"].create(
            {
                "name": "Exento F023",
                "amount": 0,
                "amount_type": "percent",
                "type_tax_use": "sale",
                "country_id": cls.country_py.id,
                "tax_group_id": cls.tax_group.id,
                "l10n_py_iva_affectation": "3",
            }
        )

    def _pyg(self):
        pyg = self.env.ref("base.PYG")
        pyg.active = True
        if self.env.company.currency_id != pyg:
            self.env["res.currency.rate"].create(
                {"currency_id": pyg.id, "name": "2026-01-01", "rate": 1.0}
            )
        return pyg

    def test_pyg_without_rate_uses_total_operacion(self):
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"].create({"name": "F023"}).id,
                "currency_id": self._pyg().id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Item",
                            "quantity": 1,
                            "price_unit": 150000,
                            "tax_ids": [Command.set(self.tax.ids)],
                        }
                    )
                ],
            }
        )
        invoice.l10n_py_exchange_rate = 0
        self.assertFalse(invoice.l10n_py_amount_total_pyg)
        data = invoice._prepare_edi_document_data()
        self.assertEqual(
            data["totales"]["totalPYG"],
            data["totales"]["totalOperacion"],
        )
        self.assertEqual(data["totales"]["totalPYG"], 150000)

    def test_foreign_currency_with_rate_uses_converted_total(self):
        usd = self.env.ref("base.USD")
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"].create({"name": "F023 USD"}).id,
                "currency_id": usd.id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Item",
                            "quantity": 1,
                            "price_unit": 100,
                            "tax_ids": [Command.set(self.tax.ids)],
                        }
                    )
                ],
            }
        )
        invoice.l10n_py_exchange_rate = 7300
        invoice.invalidate_recordset(["l10n_py_amount_total_pyg"])
        data = invoice._prepare_edi_document_data()
        # 100 USD * 7300, not the foreign total labelled as guaranies.
        self.assertEqual(data["totales"]["totalPYG"], 100 * 7300)
        self.assertNotEqual(
            data["totales"]["totalPYG"],
            data["totales"]["totalOperacion"],
        )

    def test_foreign_currency_without_rate_is_refused(self):
        usd = self.env.ref("base.USD")
        usd.active = True
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"]
                .create({"name": "F023 USD no rate"})
                .id,
                "currency_id": usd.id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Item",
                            "quantity": 1,
                            "price_unit": 100,
                            "tax_ids": [Command.set(self.tax.ids)],
                        }
                    )
                ],
            }
        )
        invoice.l10n_py_exchange_rate = 0
        data = invoice._prepare_edi_document_data()
        self.assertNotEqual(
            data["totales"].get("totalPYG"),
            data["totales"]["totalOperacion"],
        )
        with self.assertRaisesRegex(UserError, "F023"):
            invoice._validate_edi_data()
