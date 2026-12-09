# Guia de Contribucion a GuarIdA

Gracias por tu interes en contribuir a **GuarIdA**. Este proyecto mantiene una unica base de codigo abierta y verificable bajo doble licencia libre disyuntiva.

---

## 1. Regla de doble licencia en contribuciones (`EUPL-1.2 OR AGPL-3.0-only`)

GuarIdA se ofrece integramente bajo la eleccion de licencia:

```text
EUPL-1.2 OR AGPL-3.0-only
```

**Condicion esencial para aceptar contribuciones:**

Al enviar un *Pull Request*, parche o cualquier aportacion a este repositorio, declaras y aceptas que tu contribucion queda incorporada **simultaneamente bajo ambas licencias alternativas** (**[EUPL-1.2](LICENSES/EUPL-1.2.txt)** y **[AGPL-3.0-only](LICENSES/AGPL-3.0-only.txt)**), de modo que cualquier usuario o entidad pueda elegir cualquiera de las dos opciones sobre la totalidad de la base de codigo.

Si una contribucion solo pudiera distribuirse bajo una de las dos licencias y no bajo ambas, no podra ser aceptada en el repositorio principal.

---

## 2. Certificacion de origen obligatoria (DCO 1.1)

Todos los commits deben incluir la linea de certificacion del **[Developer Certificate of Origin v1.1 (DCO)](DCO)**:

```text
Signed-off-by: Tu Nombre Completo <tu.correo@ejemplo.com>
```

Puedes anadirla automaticamente en Git con la opcion `-s`:

```bash
git commit -s -m "Descripcion clara del cambio"
```

### Alcance juridico del DCO 1.1

- Al firmar con `Signed-off-by`, certificas los puntos (a)-(d) del [DCO 1.1](DCO), acreditando que tienes derecho legal a enviar la contribucion bajo las licencias aplicables del proyecto (`EUPL-1.2 OR AGPL-3.0-only`).
- El DCO 1.1 **no transfiere tus derechos de autor** (no es un CLA de cesion de copyright) ni concede facultades adicionales de relicenciamiento fuera de las dos licencias declaradas en [LICENSING.md](LICENSING.md).

---

## 3. Estandares tecnicos y verificacion previa

1. **Codigo y pruebas:** coloca el codigo fuente en `src/` y las pruebas en `tests/`. Ejecuta la suite antes de abrir PR:
   ```powershell
   .\runtime\python\python.exe -m unittest discover -s tests -v
   ```
2. **Documentacion:** actualiza `docs/` siguiendo [AGENTS.md](AGENTS.md) y el estandar de fichas tecnicas en `docs/PLANTILLAS/`.
3. **Seguridad y privacidad:** nunca incluyas tokens PAT, claves API, bases de datos locales (`datos/*.db`), logs ni binarios en commits.
4. **Cabeceras y trazabilidad REUSE:** las licencias del repositorio estan declaradas en [REUSE.toml](REUSE.toml). Si incorporas archivos de terceros con otra licencia compatible, documentalo explicitamente y verifica su compatibilidad con `EUPL-1.2 OR AGPL-3.0-only`.
