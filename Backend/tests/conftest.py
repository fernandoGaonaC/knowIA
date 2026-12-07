"""Configuración común de las pruebas.

Importar ``app.core.logger`` registra el nivel personalizado ``AGENTE`` que
usan los nodos del grafo. En producción lo hace ``app.main`` al arrancar.
"""

import app.core.logger  # noqa: F401
