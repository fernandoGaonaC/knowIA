#!/bin/sh
set -e

# Espera a que Qdrant responda antes de arrancar el backend para que la
# inicialización automática del RAG pueda consultar sus colecciones.
python - <<'PY'
import os
import time
import urllib.request

url = os.environ.get("QDRANT_URL", "http://qdrant:6333").rstrip("/")
limite = int(os.environ.get("QDRANT_WAIT_SECONDS", "60"))
inicio = time.monotonic()

while time.monotonic() - inicio < limite:
    try:
        with urllib.request.urlopen(f"{url}/readyz", timeout=2) as respuesta:
            if respuesta.status == 200:
                break
    except Exception:
        time.sleep(2)
else:
    print(
        f"Qdrant no respondió en {limite}s ({url}); el backend arrancará igualmente.",
        flush=True,
    )
PY

exec "$@"
