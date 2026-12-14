import base64

from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestCertificateGroups(TransactionCase):
    def test_internal_user_cannot_read_pkcs12_password(self):
        company = self.env.company
        company.sudo().l10n_py_certificate_password = "secret-pfx"
        user = self.env["res.users"].create(
            {
                "name": "Internal no acct",
                "login": "internal_no_acct",
                "group_ids": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )
        with self.assertRaises(AccessError):
            company.with_user(user).read(["l10n_py_certificate_password"])

    def test_invoicing_user_reaches_pkcs12_through_connector(self):
        """Sending stays sudo: the invoicing user gets the PKCS12 bytes."""
        company = self.env.company
        company.sudo().write(
            {
                "l10n_py_certificate": base64.b64encode(b"pfx-bytes"),
                "l10n_py_certificate_password": "secret-pfx",
            }
        )
        self.env["l10n_py.edi.connector"].sudo().search(
            [("company_id", "=", company.id)]
        ).unlink()
        connector = (
            self.env["l10n_py.edi.connector"]
            .sudo()
            .create(
                {
                    "name": "SIFEN PKCS12",
                    "company_id": company.id,
                    "provider_type": "sifen",
                    "environment": "test",
                    "l10n_py_csc": "CSCSECRET",
                    "l10n_py_idcsc": "0001",
                }
            )
        )
        user = self.env["res.users"].create(
            {
                "name": "Invoicing PKCS12",
                "login": "invoicing_pkcs12",
                "group_ids": [
                    (6, 0, [self.env.ref("account.group_account_invoice").id])
                ],
            }
        )
        with self.assertRaises(AccessError):
            connector.with_user(user).read(["l10n_py_csc", "l10n_py_idcsc"])
        move = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"].create({"name": "C"}).id,
                "company_id": company.id,
            }
        )
        fetched = move.with_user(user)._get_edi_connector()
        cert, password = fetched._sifen_get_pkcs12()
        self.assertEqual(cert, b"pfx-bytes")
        self.assertEqual(password, "secret-pfx")
