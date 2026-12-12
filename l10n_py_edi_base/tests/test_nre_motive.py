from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install", "l10n_py")
class TestNreMotive(TransactionCase):
    """NRE motive keys must match SIFEN iMotEmiNR."""

    def test_entre_locales_is_sifen_7(self):
        field = self.env["account.move"]._fields["l10n_py_nre_motive"]
        self.assertEqual(field.selection[6][0], "7")
        self.assertIn("locales", field.selection[6][1].lower())

    def test_importacion_is_sifen_5(self):
        field = self.env["account.move"]._fields["l10n_py_nre_motive"]
        self.assertIn("import", dict(field.selection)["5"].lower())

    def test_payload_sends_sifen_codes(self):
        nre = self.env.ref("l10n_py_account.dc_py_nr")
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"].create({"name": "NRE"}).id,
                "l10n_latam_document_type_id": nre.id,
                "l10n_py_nre_motive": "7",
            }
        )
        data = invoice._prepare_edi_document_data()
        self.assertEqual(data.get("remision", {}).get("motivo"), 7)
