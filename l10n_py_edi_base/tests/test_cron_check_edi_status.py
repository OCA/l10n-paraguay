from unittest.mock import MagicMock, patch

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install", "l10n_py")
class TestCronCheckEdiStatus(TransactionCase):
    """_cron_check_edi_status must apply check_status, not discard it."""

    def _pending_move(self, cdc="01800123456001001000000112025011515158482505"):
        move = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"].create({"name": "Cron EDI"}).id,
            }
        )
        move.write({"l10n_py_edi_status": "sent", "l10n_py_cdc": cdc})
        return move

    def test_check_status_success_marks_accepted_and_generates_kude(self):
        move = self._pending_move()
        fake_connector = MagicMock()
        fake_connector.check_status.return_value = {
            "success": True,
            "result": {"status": "Aprobado", "cdc": move.l10n_py_cdc},
        }
        with (
            patch.object(
                type(self.env["l10n_py.edi.connector"]),
                "search",
                return_value=fake_connector,
            ),
            patch.object(type(move), "_generate_kude") as mock_kude,
        ):
            self.env["account.move"]._cron_check_edi_status()
        fake_connector.check_status.assert_called_with(move.l10n_py_cdc)
        move.invalidate_recordset()
        self.assertEqual(move.l10n_py_edi_status, "accepted")
        self.assertEqual(move.l10n_py_edi_message, "Documento aceptado exitosamente")
        mock_kude.assert_called_once()

    def test_check_status_rejected_marks_rejected(self):
        move = self._pending_move()
        fake_connector = MagicMock()
        fake_connector.check_status.return_value = {
            "success": False,
            "result": {"status": "Rechazado"},
            "error": "Rechazado por SET",
        }
        with patch.object(
            type(self.env["l10n_py.edi.connector"]),
            "search",
            return_value=fake_connector,
        ):
            self.env["account.move"]._cron_check_edi_status()
        move.invalidate_recordset()
        self.assertEqual(move.l10n_py_edi_status, "rejected")
        self.assertIn("Rechazado", move.l10n_py_edi_message)

    def test_check_status_0420_marks_rejected(self):
        """0420 means the CDC does not exist, so the invoice can be sent again."""
        move = self._pending_move()
        fake_connector = MagicMock()
        fake_connector.check_status.return_value = {
            "success": False,
            "error": "CDC inexistente",
            "result": {"code": "0420", "status": "Rechazado"},
        }
        with patch.object(
            type(self.env["l10n_py.edi.connector"]),
            "search",
            return_value=fake_connector,
        ):
            self.env["account.move"]._cron_check_edi_status()
        move.invalidate_recordset()
        self.assertEqual(move.l10n_py_edi_status, "rejected")
        self.assertIn("CDC inexistente", move.l10n_py_edi_message)

    def test_check_status_no_response_does_not_change_status(self):
        move = self._pending_move()
        fake_connector = MagicMock()
        fake_connector.check_status.return_value = {
            "success": False,
            "error": "Sin respuesta del SIFEN",
        }
        with patch.object(
            type(self.env["l10n_py.edi.connector"]),
            "search",
            return_value=fake_connector,
        ):
            self.env["account.move"]._cron_check_edi_status()
        move.invalidate_recordset()
        self.assertEqual(move.l10n_py_edi_status, "sent")
