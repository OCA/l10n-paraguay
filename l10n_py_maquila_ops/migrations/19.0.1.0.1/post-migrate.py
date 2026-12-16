# Copyright 2026 KMEE
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Recompute stored date_deadline after date_extended became a dependency.

    Admissions that were already extended kept the pre-extension deadline.
    The expiry cron would mark them expired on its first run.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    admissions = env["l10n_py.maquila.admission"].search([])
    env.add_to_compute(admissions._fields["date_deadline"], admissions)
    env.flush_all()
