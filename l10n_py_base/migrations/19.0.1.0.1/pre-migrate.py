# Copyright 2026 Tiago Chaves
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).


def migrate(cr, version):
    """Clear colliding SET department codes before the XML swap.

    Canindeyú/Pte. Hayes/Boquerón/Alto Paraguay used codes 15-18 in the
    wrong order. PostgreSQL UNIQUE allows several NULLs, so codes are
    cleared first; the XML then writes the official SIFEN values.

    Also drop the city SET-code unique constraint: several Asunción
    neighbourhoods share SIFEN city code 1.
    """
    cr.execute(
        """
        UPDATE res_country_state SET l10n_py_code = NULL
        WHERE country_id = (SELECT id FROM res_country WHERE code = 'PY')
          AND l10n_py_code IN (15, 16, 17, 18)
        """
    )
    cr.execute(
        """
        ALTER TABLE res_city
        DROP CONSTRAINT IF EXISTS res_city_l10n_py_code_unique
        """
    )
    cr.execute(
        """
        ALTER TABLE res_city
        DROP CONSTRAINT IF EXISTS res_city__l10n_py_code_unique
        """
    )
    cr.execute(
        """
        ALTER TABLE res_city
        DROP CONSTRAINT IF EXISTS res_city_l10n_py_code_uniq
        """
    )
