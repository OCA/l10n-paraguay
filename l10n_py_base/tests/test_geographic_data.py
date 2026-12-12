from psycopg2 import IntegrityError

from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.tools import mute_logger


@tagged("post_install", "-at_install", "l10n_py")
class TestGeographicData(TransactionCase):
    """Tests para datos geográficos de Paraguay"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.country_py = cls.env.ref("base.py")

    def test_departments_loaded(self):
        """17 departamentos PY deben estar cargados"""
        departments = self.env["res.country.state"].search(
            [("country_id", "=", self.country_py.id)]
        )
        self.assertGreaterEqual(
            len(departments), 17, "Debe haber al menos 17 departamentos"
        )

    def test_department_set_codes(self):
        """Departamentos deben tener códigos SET"""
        departments = self.env["res.country.state"].search(
            [
                ("country_id", "=", self.country_py.id),
                ("l10n_py_code", "!=", False),
                ("l10n_py_code", "!=", 0),
            ]
        )
        self.assertGreater(
            len(departments), 0, "Al menos un departamento debe tener código SET"
        )

    def test_sifen_department_codes(self):
        """SIFEN department codes 1-18 (Canindeyú is 18, not 15)."""
        expected = {
            "l10n_py_base.state_py_asuncion": 1,
            "l10n_py_base.state_py_concepcion": 2,
            "l10n_py_base.state_py_san_pedro": 3,
            "l10n_py_base.state_py_cordillera": 4,
            "l10n_py_base.state_py_guaira": 5,
            "l10n_py_base.state_py_caaguazu": 6,
            "l10n_py_base.state_py_caazapa": 7,
            "l10n_py_base.state_py_itapua": 8,
            "l10n_py_base.state_py_misiones": 9,
            "l10n_py_base.state_py_paraguari": 10,
            "l10n_py_base.state_py_alto_parana": 11,
            "l10n_py_base.state_py_central": 12,
            "l10n_py_base.state_py_neembucu": 13,
            "l10n_py_base.state_py_amambay": 14,
            "l10n_py_base.state_py_presidente_hayes": 15,
            "l10n_py_base.state_py_boqueron": 16,
            "l10n_py_base.state_py_alto_paraguay": 17,
            "l10n_py_base.state_py_canindeyu": 18,
        }
        for xmlid, code in expected.items():
            state = self.env.ref(xmlid)
            self.assertEqual(state.l10n_py_code, code, xmlid)

    def test_sifen_city_and_district_codes(self):
        """Cities carry SIFEN locality and district codes (cCiuRec/cDisRec)."""
        lambare = self.env.ref("l10n_py_base.city_py_11_07")
        self.assertEqual(lambare.l10n_py_code, "6106")
        self.assertEqual(lambare.l10n_py_district_code, 169)
        asuncion = self.env.ref("l10n_py_base.city_py_00_10")
        self.assertEqual(asuncion.l10n_py_code, "1")
        self.assertEqual(asuncion.l10n_py_district_code, 1)
        cities = self.env["res.city"].search([("country_id", "=", self.country_py.id)])
        without_district = cities.filtered(lambda c: not c.l10n_py_district_code)
        self.assertFalse(
            without_district,
            "Cities missing district code: {}".format(
                ", ".join(without_district.mapped("name"))
            ),
        )

    def test_partner_related_district_code(self):
        """Partner district follows the selected city."""
        lambare = self.env.ref("l10n_py_base.city_py_11_07")
        partner = self.env["res.partner"].create(
            {
                "name": "Geo Partner",
                "country_id": self.country_py.id,
                "state_id": lambare.state_id.id,
                "city_id": lambare.id,
            }
        )
        self.assertEqual(partner.l10n_py_city_code, "6106")
        self.assertEqual(partner.l10n_py_district_code, 169)

    def test_cities_loaded(self):
        """Ciudades PY deben estar cargadas"""
        cities = self.env["res.city"].search([("country_id", "=", self.country_py.id)])
        self.assertGreater(len(cities), 0, "Debe haber ciudades cargadas")

    def test_neighborhoods_loaded(self):
        """Barrios deben estar cargados"""
        neighborhoods = self.env["l10n_py.neighborhood"].search([])
        self.assertGreater(len(neighborhoods), 0, "Debe haber barrios cargados")

    @mute_logger("odoo.sql_db")
    def test_set_code_unique_per_country(self):
        """Dos departamentos del mismo país no pueden compartir el código SET"""
        State = self.env["res.country.state"]
        State.create(
            {
                "name": "PY Test Dept A",
                "country_id": self.country_py.id,
                "code": "QW",
                "l10n_py_code": 9991,
            }
        )
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            State.create(
                {
                    "name": "PY Test Dept B",
                    "country_id": self.country_py.id,
                    "code": "QX",
                    "l10n_py_code": 9991,
                }
            )

    def test_set_code_reused_across_countries(self):
        """El mismo código SET se permite en países distintos (único por país)"""
        State = self.env["res.country.state"]
        country_ar = self.env.ref("base.ar")
        State.create(
            {
                "name": "PY Test Dept",
                "country_id": self.country_py.id,
                "code": "QY",
                "l10n_py_code": 9992,
            }
        )
        state_ar = State.create(
            {
                "name": "AR Test Prov",
                "country_id": country_ar.id,
                "code": "QY",
                "l10n_py_code": 9992,
            }
        )
        self.assertTrue(state_ar.id)
