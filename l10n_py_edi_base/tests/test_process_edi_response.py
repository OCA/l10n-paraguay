from unittest.mock import patch

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install", "l10n_py")
class TestProcessEdiResponse(TransactionCase):
    def _invoice(self):
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"].create({"name": "Lote"}).id,
            }
        )
        invoice.l10n_py_edi_status = "sent"
        return invoice

    def test_lote_without_delist_is_stored_as_processing(self):
        invoice = self._invoice()
        invoice._process_edi_response(
            {"success": True, "result": {"loteId": "123", "edi_status": "processing"}}
        )
        self.assertEqual(invoice.l10n_py_edi_batch_id, "123")
        self.assertEqual(invoice.l10n_py_edi_status, "processing")

    def test_lote_without_status_keeps_sent(self):
        invoice = self._invoice()
        invoice._process_edi_response({"success": True, "result": {"loteId": "55"}})
        self.assertEqual(invoice.l10n_py_edi_batch_id, "55")
        self.assertEqual(invoice.l10n_py_edi_status, "sent")

    def test_delist_defaults_to_accepted(self):
        invoice = self._invoice()
        with patch.object(type(invoice), "_generate_kude"):
            invoice._process_edi_response(
                {
                    "success": True,
                    "result": {
                        "loteId": "9",
                        "deList": [{"cdc": "C" * 44, "qr": "http://qr"}],
                    },
                }
            )
        self.assertEqual(invoice.l10n_py_edi_status, "accepted")
        self.assertEqual(invoice.l10n_py_edi_batch_id, "9")
        self.assertEqual(invoice.l10n_py_cdc, "C" * 44)
