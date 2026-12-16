Base localization module for Paraguay. Provides geographic data (departments,
cities, neighborhoods), RUC validation, and fiscal fields on partners.

Department codes, and the city and district codes that match one row, come
from the Código de Referencia Geográfica updated on 03/Noviembre/2025
(INE, https://www.ine.gov.py/microdatos/codigo-geografico-2022.php).
Asunción rows in this module are barrios of the single city Asunción, so
they keep their previous code. A city name that the table lists twice in
the same district is left unchanged.
