# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Remap stored NRE motives onto SIFEN iMotEmiNR.

``post_init_hook`` does not run on update. The statements stay in this
order so a value is not rewritten twice: 6 → 99, then 5 → 7, then 4 → 5.
"""

_REMAP_DONE = "l10n_py_edi_base.nre_motive_sifen_remap"


def migrate(cr, version):
    if not version:
        return
    from odoo import SUPERUSER_ID, api

    env = api.Environment(cr, SUPERUSER_ID, {})
    # The three updates are not safe to replay: a second pass reads the
    # values the first pass just wrote (5, which is now importación) and
    # turns them into entre locales.
    if env["ir.config_parameter"].sudo().get_param(_REMAP_DONE):
        return
    cr.execute(
        """
        UPDATE account_move
           SET l10n_py_nre_motive = '99'
         WHERE l10n_py_nre_motive = '6'
        """
    )
    cr.execute(
        """
        UPDATE account_move
           SET l10n_py_nre_motive = '7'
         WHERE l10n_py_nre_motive = '5'
        """
    )
    cr.execute(
        """
        UPDATE account_move
           SET l10n_py_nre_motive = '5'
         WHERE l10n_py_nre_motive = '4'
        """
    )
    env["ir.config_parameter"].sudo().set_param(_REMAP_DONE, "done")
