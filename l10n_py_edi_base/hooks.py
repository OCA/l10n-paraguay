# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).


def post_init_hook(env):
    """Map legacy NRE motive keys onto SIFEN iMotEmiNR (reverse order)."""
    cr = env.cr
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
