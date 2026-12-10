# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import sys
from pathlib import Path

# Asegurar que el directorio raíz del proyecto esté en sys.path
ruta_raiz = Path(__file__).resolve().parent
if str(ruta_raiz) not in sys.path:
    sys.path.insert(0, str(ruta_raiz))

from guarida_manager.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
