# l10n_py_base/models/res_city.py

from odoo import fields, models


class City(models.Model):
    """Extensión de res.city para Paraguay con códigos SIFEN.

    ``l10n_py_code`` is the SIFEN city/locality code (cCiuRec). Several
    historical Asunción records share the same city code because they map
    to neighbourhoods of district 1, so uniqueness is not enforced.
    """

    _inherit = "res.city"

    l10n_py_code = fields.Char(
        string="Código SET",
        size=8,
        help="Código de la ciudad/localidad según el catálogo SIFEN (cCiuRec).",
    )

    l10n_py_district_code = fields.Integer(
        string="Código Distrito SET",
        help="Código del distrito según el catálogo SIFEN (cDisRec).",
    )
