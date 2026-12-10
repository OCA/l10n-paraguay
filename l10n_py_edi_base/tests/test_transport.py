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
        self.assertEqual(transport.display_name, "Trans PY")

    def test_link_on_invoice_write(self):
        transport = self.env["l10n_py.transport"].create({"transport_mode": "1"})
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"].create({"name": "T"}).id,
                "l10n_py_transport_id": transport.id,
            }
        )
        self.assertEqual(transport.move_id, invoice)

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
