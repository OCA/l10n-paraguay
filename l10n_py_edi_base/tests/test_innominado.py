# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from datetime import date, timedelta

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install", "l10n_py")
class TestInnominadoCustomer(TransactionCase):
    """Innominado (iTipIDRec=4): auto dNumIDRec=0, street only for NRE/B2F,
    Gs. 7.000.000 nomination check uses the document type (#90)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.country_py = cls.env.ref("base.py")
        cls.pyg = cls.env.ref("base.PYG")
        cls.company = cls.env["res.company"].create(
            {
                "name": "Test Innominado Co",
                "country_id": cls.country_py.id,
                "currency_id": cls.pyg.id,
                "l10n_py_ruc": "80009401",
                "account_fiscal_country_id": cls.country_py.id,
            }
        )
        cls.doc_type_invoice = cls.env["l10n_latam.document.type"].search(
            [("country_id", "=", cls.country_py.id), ("code", "=", "1")],
            limit=1,
        )
        if not cls.doc_type_invoice:
            cls.doc_type_invoice = cls.env["l10n_latam.document.type"].create(
                {
                    "name": "Factura",
                    "code": "1",
                    "country_id": cls.country_py.id,
                    "internal_type": "invoice",
                }
            )
        cls.doc_type_nre = cls.env["l10n_latam.document.type"].search(
            [("country_id", "=", cls.country_py.id), ("code", "=", "7")],
            limit=1,
        )
        if not cls.doc_type_nre:
            cls.doc_type_nre = cls.env["l10n_latam.document.type"].create(
                {
                    "name": "Nota de Remisión",
                    "code": "7",
                    "country_id": cls.country_py.id,
                    "internal_type": "invoice",
                }
            )
        today = date.today()
        cls.authorization = cls.env["account.authorization"].create(
            {
                "name": "12345090",
                "date_from": today - timedelta(days=30),
                "date_to": today + timedelta(days=335),
                "invoice_number_from": 1,
                "invoice_number_to": 10000,
                "establishment": "001",
                "expedition_point": "001",
                "l10n_latam_document_type_id": cls.doc_type_invoice.id,
                "company_id": cls.company.id,
            }
        )
        cls.journal = (
            cls.env["account.journal"]
            .with_company(cls.company)
            .create(
                {
                    "name": "Test Journal Innominado",
                    "type": "sale",
                    "code": "TINN",
                    "company_id": cls.company.id,
                    "l10n_py_establishment": "001",
                    "l10n_py_point": "001",
                    "l10n_py_authorization_id": cls.authorization.id,
                }
            )
        )
        income = (
            cls.env["account.account"]
            .with_company(cls.company)
            .search(
                [
                    ("company_ids", "in", cls.company.id),
                    ("account_type", "=", "income"),
                ],
                limit=1,
            )
        )
        if not income:
            income = cls.env["account.account"].create(
                {
                    "name": "Ingresos Innominado",
                    "code": "400090",
                    "account_type": "income",
                    "company_ids": [Command.set([cls.company.id])],
                }
            )
        cls.account_income = income
        receivable = (
            cls.env["account.account"]
            .with_company(cls.company)
            .search(
                [
                    ("company_ids", "in", cls.company.id),
                    ("account_type", "=", "asset_receivable"),
                ],
                limit=1,
            )
        )
        if not receivable:
            receivable = cls.env["account.account"].create(
                {
                    "name": "Cuentas por Cobrar Innominado",
                    "code": "110090",
                    "account_type": "asset_receivable",
                    "reconcile": True,
                    "company_ids": [Command.set([cls.company.id])],
                }
            )
        cls.account_receivable = receivable
        tax_group = cls.env["account.tax.group"].create(
            {"name": "Exento Innominado", "country_id": cls.country_py.id}
        )
        cls.tax_exempt = (
            cls.env["account.tax"]
            .with_company(cls.company)
            .create(
                {
                    "name": "Exento Innominado",
                    "amount": 0.0,
                    "amount_type": "percent",
                    "type_tax_use": "sale",
                    "tax_group_id": tax_group.id,
                    "company_id": cls.company.id,
                }
            )
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Producto innominado",
                "type": "consu",
                "l10n_py_ncm_code": "01012100",
            }
        )
        cls.partner_innominado = cls.env["res.partner"].create(
            {
                "name": "Walk-in",
                "country_id": cls.country_py.id,
                "l10n_py_taxpayer_type": "2",
                "l10n_py_doc_type": "4",
            }
        )
        cls.partner_innominado.with_company(
            cls.company
        ).property_account_receivable_id = cls.account_receivable

    def _invoice(self, partner, price, doc_type=None):
        return (
            self.env["account.move"]
            .with_company(self.company)
            .create(
                {
                    "move_type": "out_invoice",
                    "partner_id": partner.id,
                    "journal_id": self.journal.id,
                    "company_id": self.company.id,
                    "currency_id": self.pyg.id,
                    "l10n_latam_document_type_id": (
                        doc_type or self.doc_type_invoice
                    ).id,
                    "invoice_line_ids": [
                        Command.create(
                            {
                                "product_id": self.product.id,
                                "name": "Item",
                                "quantity": 1,
                                "price_unit": price,
                                "tax_ids": [Command.set([self.tax_exempt.id])],
                                "account_id": self.account_income.id,
                            }
                        )
                    ],
                }
            )
        )

    def test_innominado_fills_zero_and_sin_nombre(self):
        inv = self._invoice(self.partner_innominado, 100000)
        data = inv._prepare_customer_data()
        self.assertEqual(data["documentoTipo"], 5)
        self.assertEqual(data["documentoNumero"], "0")
        inv.partner_id = self.env["res.partner"].new(
            {
                "l10n_py_doc_type": "4",
                "l10n_py_taxpayer_type": "2",
                "country_id": self.country_py.id,
            }
        )
        data = inv._prepare_customer_data()
        self.assertEqual(data["razonSocial"], "Sin Nombre")

    def test_innominado_without_street_passes_domestic_invoice(self):
        inv = self._invoice(self.partner_innominado, 100000)
        inv._validate_edi_data()

    def test_innominado_nre_requires_street(self):
        inv = self._invoice(self.partner_innominado, 100000, self.doc_type_nre)
        with self.assertRaises(UserError) as cm:
            inv._validate_edi_data()
        self.assertIn("dirección", str(cm.exception).lower())

    def test_innominado_above_threshold_is_rejected(self):
        self.partner_innominado.l10n_py_doc_number = "0"
        self.partner_innominado.street = "Calle Inventada"
        inv = self._invoice(self.partner_innominado, 8000000)
        with self.assertRaises(UserError) as cm:
            inv._validate_edi_data()
        self.assertIn("innominado", str(cm.exception).lower())
        self.assertIn("7.000.000", str(cm.exception))
