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
