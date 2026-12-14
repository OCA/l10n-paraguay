from unittest.mock import MagicMock, patch

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install", "l10n_py")
class TestEdiWizards(TransactionCase):
    """Send/cancel wizards must be reachable and share cancel deadline logic."""

    def test_window_actions_exist(self):
        send = self.env.ref("l10n_py_edi_base.action_account_move_send_edi_wizard")
        cancel = self.env.ref("l10n_py_edi_base.action_l10n_py_edi_cancel_wizard")
        self.assertEqual(send.res_model, "account.move.send.edi.wizard")
        self.assertEqual(cancel.res_model, "l10n_py.edi.cancel.wizard")
        self.assertEqual(send.target, "new")
        self.assertEqual(cancel.target, "new")
        self.assertFalse(send.binding_model_id)
        self.assertFalse(cancel.binding_model_id)

    def test_invoice_form_opens_wizards(self):
        send = self.env.ref("l10n_py_edi_base.action_account_move_send_edi_wizard")
        cancel = self.env.ref("l10n_py_edi_base.action_l10n_py_edi_cancel_wizard")
        arch = self.env.ref("l10n_py_edi_base.view_move_form_edi").arch
        self.assertIn(f'name="{send.id}"', arch)
        self.assertIn(f'name="{cancel.id}"', arch)
        self.assertIn("Enviar a EDI", arch)
        self.assertIn("Cancelar EDI", arch)
        self.assertIn('type="action"', arch)

    def test_cancel_wizard_uses_invoice_deadline_not_write_date(self):
        self.assertFalse(
            hasattr(
                self.env["l10n_py.edi.cancel.wizard"],
                "_check_cancel_deadline",
            )
        )

    def test_cancel_wizard_passes_motive(self):
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"].create({"name": "Wiz"}).id,
            }
        )
        invoice.l10n_py_cdc = "01800123456001001000000112025011515158482505"
        wizard = (
            self.env["l10n_py.edi.cancel.wizard"]
            .with_context(active_id=invoice.id)
            .create({"motive": "Error de carga"})
        )
        fake = MagicMock()
        fake.cancel_document.return_value = {"success": True}
        with (
            patch.object(type(invoice), "_get_edi_connector", return_value=fake),
            patch.object(type(invoice), "_validate_cancel_deadline"),
        ):
            wizard.action_cancel()
        fake.cancel_document.assert_called_once_with(
            invoice.l10n_py_cdc, reason="Error de carga"
        )
        self.assertEqual(invoice.l10n_py_edi_status, "cancelled")

    def test_send_wizard_requires_invoice(self):
        wizard = self.env["account.move.send.edi.wizard"].new({})
        with self.assertRaises(UserError):
            wizard.action_send()

    def test_send_wizard_reports_rejection(self):
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"].create({"name": "Wiz Send"}).id,
            }
        )
        wizard = self.env["account.move.send.edi.wizard"].create(
            {"invoice_id": invoice.id}
        )

        def _reject():
            invoice.l10n_py_edi_status = "rejected"
            invoice.l10n_py_edi_message = "CDC duplicado"

        with patch.object(type(invoice), "action_send_edi", side_effect=_reject):
            action = wizard.action_send()
        self.assertEqual(action["params"]["type"], "danger")
        self.assertEqual(action["params"]["title"], "Envío rechazado")
        self.assertIn("CDC duplicado", action["params"]["message"])
