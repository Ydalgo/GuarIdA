# Norma Universal: Licencias y Cumplimiento — GuarIdA

> Referencia normativa de licenciamiento y trazabilidad de origen, alineada con [`LICENSING.md`](../LICENSING.md), [`LICENSE`](../LICENSE), [`DCO`](../DCO) y [`REUSE.toml`](../REUSE.toml).

## 1. Modelo de licenciamiento

**GuarIdA** se distribuye bajo doble licencia libre disyuntiva:

```text
SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
```

- [`LICENSES/EUPL-1.2.txt`](../LICENSES/EUPL-1.2.txt) — European Union Public Licence v. 1.2.
- [`LICENSES/AGPL-3.0-only.txt`](../LICENSES/AGPL-3.0-only.txt) — GNU Affero General Public License v3.0 (estrictamente `-only`).

## 2. Cobertura SPDX y REUSE

- La cobertura SPDX se declara mediante [`REUSE.toml`](../REUSE.toml) y cabeceras `SPDX-FileCopyrightText` / `SPDX-License-Identifier` en los archivos fuente.
- Toda nueva dependencia externa debe ser compatible con `EUPL-1.2 OR AGPL-3.0-only` y quedar reflejada en los manifiestos y el SBOM.

## 3. Contribuciones y DCO 1.1

- Toda contribucion requiere certificacion de origen mediante `Signed-off-by: Nombre <correo>` conforme a **[DCO 1.1](../DCO)**.
- Las contribuciones aceptadas se incorporan bajo ambas licencias alternativas sin transferencia de derechos de autor.
