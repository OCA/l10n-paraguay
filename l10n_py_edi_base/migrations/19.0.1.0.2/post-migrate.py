# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Give existing EDI logs a company and stop sharing logs that have none.

The record rule is ``noupdate``, so an installed database keeps the old
domain that treated an empty ``company_id`` as visible to every company.
"""


def migrate(cr, version):
    if not version:
        return
    cr.execute(
        """
        UPDATE l10n_py_edi_log AS log
           SET company_id = move.company_id
          FROM account_move AS move
         WHERE log.document_id = move.id
           AND log.company_id IS NULL
           AND move.company_id IS NOT NULL
        """
    )
    cr.execute(
        """
        UPDATE ir_rule AS rule
           SET domain_force = '[(''company_id'', ''in'', company_ids)]'
          FROM ir_model_data AS data
         WHERE data.module = 'l10n_py_edi_base'
           AND data.name = 'rule_l10n_py_edi_log_multi_company'
           AND data.model = 'ir.rule'
           AND rule.id = data.res_id
        """
    )
