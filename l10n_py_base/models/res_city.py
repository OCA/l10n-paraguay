# l10n_py_base/models/res_city.py

from odoo import fields, models


class City(models.Model):
    """Extensión de res.city para Paraguay con código SET.

    Este objeto extiende res.city para incluir el código SET
    (Subsecretaría de Estado de Tributación) necesario para
    documentos fiscales en Paraguay.
    """

    _inherit = "res.city"

    l10n_py_code = fields.Char(
        string="Código SET",
        size=4,
        help=(
            "Código de la ciudad (cCiu) del Código de Referencia Geográfica "
            "del INE, actualizado el 03/Noviembre/2025."
        ),
    )
    l10n_py_district_code = fields.Integer(
        string="Código Distrito",
        help=(
            "Código de distrito (cDis) de la misma tabla. Vacío cuando el "
            "registro es un barrio de Asunción o el nombre no es unívoco."
        ),
    )

    _l10n_py_code_unique = models.Constraint(
        "unique(l10n_py_code, country_id)",
        "El código SET de la ciudad debe ser único por país",
    )
