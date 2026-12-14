from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install", "l10n_py")
class TestTransportFromInvoice(TransactionCase):
    def test_create_without_move_id(self):
        transport = self.env["l10n_py.transport"].create(
            {
                "transport_mode": "1",
                "transporter_name": "Trans PY",
            }
        )
        self.assertFalse(transport.move_id)
        self.assertEqual(transport.company_id, self.env.company)
        self.assertEqual(transport.display_name, "Trans PY")
        self.assertNotIn("\u2014", transport.display_name)

    def test_link_on_invoice_write(self):
        transport = self.env["l10n_py.transport"].create(
            {"transport_mode": "1", "transporter_name": "Trans PY"}
        )
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"].create({"name": "T"}).id,
                "l10n_py_transport_id": transport.id,
            }
        )
        self.assertEqual(transport.move_id, invoice)
        self.assertEqual(transport.company_id, invoice.company_id)
        expected = " - ".join(p for p in [invoice.name, "Trans PY"] if p)
        self.assertEqual(transport.display_name, expected)
        self.assertNotIn("\u2014", transport.display_name)

    def test_replace_transport_clears_previous_move(self):
        first = self.env["l10n_py.transport"].create(
            {"transport_mode": "1", "transporter_name": "Uno"}
        )
        second = self.env["l10n_py.transport"].create(
            {"transport_mode": "1", "transporter_name": "Dos"}
        )
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"].create({"name": "T"}).id,
                "l10n_py_transport_id": first.id,
            }
        )
        invoice.l10n_py_transport_id = second
        self.assertFalse(first.move_id)
        self.assertEqual(second.move_id, invoice)
        self.assertEqual(first.company_id, self.env.company)
        self.assertEqual(second.company_id, invoice.company_id)

    def test_invoicing_user_can_create_transport(self):
        group = self.env.ref("account.group_account_invoice", raise_if_not_found=False)
        if not group:
            self.skipTest("account.group_account_invoice missing")
        user = self.env["res.users"].create(
            {
                "name": "Billing",
                "login": "billing_transport",
                "group_ids": [(6, 0, [group.id])],
            }
        )
        self.env["l10n_py.transport"].with_user(user).create({"transport_mode": "1"})
