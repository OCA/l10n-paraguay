from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install", "l10n_py")
class TestResPartnerCheckDigit(TransactionCase):
    """A check digit typed by the user is never silently replaced"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Partner = cls.env["res.partner"]
        cls.country_py = cls.env.ref("base.py")
        cls.it_ruc = cls.env.ref("l10n_py_base.it_ruc")
        cls.it_ci = cls.env.ref("l10n_py_base.it_ci")

    def _vals(self, vat, **kwargs):
        return dict(
            {
                "name": "Check digit",
                "country_id": self.country_py.id,
                "l10n_latam_identification_type_id": self.it_ruc.id,
                "vat": vat,
            },
            **kwargs,
        )

    def _create_legacy(self, **kwargs):
        """Partner stored with a wrong check digit, as older data may be"""
        partner = self.Partner.create(self._vals("80028061-0", **kwargs))
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE res_partner SET vat = %s WHERE id = %s",
            ("80028061-5", partner.id),
        )
        self.env.invalidate_all()
        return partner

    def test_create_wrong_digit_refused(self):
        with self.assertRaisesRegex(ValidationError, "80028061-0"):
            self.Partner.create(self._vals("80028061-5"))

    def test_create_wrong_digit_without_country_refused(self):
        with self.assertRaisesRegex(ValidationError, "80028061-0"):
            self.Partner.create(self._vals("80028061-5", country_id=False))

    def test_create_non_numeric_digit_refused(self):
        for vat in ["80028061-X", "80028061-00"]:
            with self.assertRaisesRegex(ValidationError, "80028061-0"):
                self.Partner.create(self._vals(vat))

    def test_create_fills_missing_digit(self):
        for vat in ["80028061", "80028061-", " 80028061-0 "]:
            partner = self.Partner.create(self._vals(vat))
            self.assertEqual(partner.vat, "80028061-0")

    def test_write_wrong_digit_refused(self):
        partner = self.Partner.create(self._vals("80028061-0"))
        with self.assertRaisesRegex(ValidationError, "80028061-0"):
            partner.write({"vat": "80028061-5"})

    def test_bulk_write_wrong_digit_refused(self):
        partners = self.Partner.create(
            [self._vals("80012345-0"), self._vals("80028061-0")]
        )
        with self.assertRaisesRegex(ValidationError, "80099999"):
            partners.write({"vat": "80099999-0"})

    def test_change_to_ruc_type_with_wrong_digit_refused(self):
        partner = self.Partner.create(
            self._vals("80028061-5", l10n_latam_identification_type_id=self.it_ci.id)
        )
        with self.assertRaisesRegex(ValidationError, "80028061-0"):
            partner.write({"l10n_latam_identification_type_id": self.it_ruc.id})

    def test_ruc_field_with_wrong_digit_refused(self):
        with self.assertRaisesRegex(ValidationError, "80028061-0"):
            self.Partner.create({"name": "Via RUC", "l10n_py_ruc": "80028061-5"})

    def test_ruc_field_with_right_digit(self):
        partner = self.Partner.create({"name": "Via RUC", "l10n_py_ruc": "80028061-0"})
        self.assertEqual(partner.vat, "80028061-0")

    def test_no_vat_validation_keeps_typed_value(self):
        partner = self.Partner.with_context(no_vat_validation=True).create(
            self._vals("80028061-5")
        )
        self.assertEqual(partner.vat, "80028061-5")

    def test_legacy_value_other_fields(self):
        partner = self._create_legacy()
        partner.write({"name": "Renamed"})
        self.assertEqual(partner.vat, "80028061-5")

    def test_legacy_value_not_typed_is_fixed_as_before(self):
        """Writes that do not bring a new number keep the previous behaviour"""
        partner = self._create_legacy()
        partner.write({"country_id": self.country_py.id})
        self.assertEqual(partner.vat, "80028061-0")
        partner = self._create_legacy()
        partner.write({"vat": "80028061-5"})
        self.assertEqual(partner.vat, "80028061-0")

    def test_contact_of_legacy_company(self):
        """The number synced from the parent company does not block the contact"""
        company = self._create_legacy(is_company=True)
        typed = {
            "l10n_latam_identification_type_id": self.it_ruc.id,
            "vat": "80028061-5",
        }
        for vals in [{}, typed]:
            contact = self.Partner.create(
                dict(
                    {
                        "name": "Contact",
                        "parent_id": company.id,
                        "country_id": self.country_py.id,
                    },
                    **vals,
                )
            )
            self.assertEqual(contact.vat, "80028061-0")

    def test_onchange_wrong_digit_keeps_value_and_warns(self):
        partner = self.Partner.new(self._vals("80028061-5"))
        result = partner._onchange_vat_l10n_py()
        self.assertEqual(partner.vat, "80028061-5")
        self.assertIn("80028061-0", result["warning"]["message"])

    def test_onchange_fills_missing_digit(self):
        partner = self.Partner.new(self._vals("80028061"))
        self.assertFalse(partner._onchange_vat_l10n_py())
        self.assertEqual(partner.vat, "80028061-0")
