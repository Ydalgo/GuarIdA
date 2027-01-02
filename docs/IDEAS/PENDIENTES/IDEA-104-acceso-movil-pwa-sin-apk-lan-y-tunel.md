# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Acceso móvil Android/iOS sin APK independiente mediante PWA, red local (LAN) y túnel seguro (Opción 1)
- **Identificador:** IDEA-104
- **Fecha de propuesta:** 2027-01-02
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Web UI (`src/guarida_manager/web/static/`), servidor HTTP (`src/guarida_manager/web/server.py`), túnel remoto (`src/guarida_manager/web/tunnel.py`), seguridad (`src/guarida_manager/security/`)

## 2. Origen y motivación

**¿De dónde surge la idea?**

De la consulta operativa del usuario (2027-01-02) sobre si es viable utilizar GuarIdA desde un teléfono móvil Android sin desarrollar ni mantener una aplicación APK independiente.

**¿Qué necesidad o mejora aborda?**

Permite controlar GuarIdA (chat local, consulta de proyectos RAG, monitorización de afinamientos en curso y acceso rápido a `/facil`) desde un móvil Android o iOS con experiencia similar a una app instalada, aprovechando la GPU, RAM y modelos grandes del PC anfitrión sin sobrecargar la batería ni la térmica del teléfono.

## 3. Descripción de la propuesta

Convertir la interfaz web autoalojada actual de GuarIdA en una **Progressive Web App (PWA)** instalable directamente desde Chrome/Edge en Android (y Safari en iOS) sin empaquetar ni firmar ningún binario APK:

1. **Soporte PWA mínimo y 100 % offline-compatible (`web/static/`):**
   - Añadir `manifest.json` (`display: "standalone"`, `start_url: "/facil"` o `"/"`, tema oscuro/claro, iconos SVG/PNG locales servidos desde `web/static/icons/`).
   - Añadir un Service Worker ligero (`sw.js`) limitado únicamente al cacheo del *app shell* estático local (sin interceptar ni almacenar respuestas sensibles de chat o tokens de sesión) para cumplir los criterios de instalabilidad de Chrome Android.
   - Incorporar metadatos `<link rel="manifest">` y `theme-color` en `index.html` y `facil.html`.
2. **Dos modos de conectividad hacia el PC anfitrión:**
   - **Remoto sin abrir puertos (ya existente):** reutilizar `GestorTunelRemoto` (`src/guarida_manager/web/tunnel.py`, `cloudflared` HTTPS saliente con canje de código de un solo uso y código QR opcional para abrir la URL desde el móvil).
   - **Red local privada (LAN / VPN privada como Tailscale o WireGuard):** opción explícita *opt-in* (desactivada por defecto para preservar `127.0.0.1` fail-closed) que permita enlazar el servidor web a una interfaz LAN/VPN con autenticación obligatoria por token de sesión y comprobación estricta de `Origin` (`origin_policy.py`), además de código QR de emparejamiento rápido en pantalla.
3. **Pulido móvil sobre la base responsive ya verificada (`390×844`):**
   - Atajo directo desde la vista móvil para alternar entre `/facil` (uso rápido en teléfono) y la consola avanzada (seguimiento en vivo de colas de afinamiento/descargas y visor web de logs).

## 4. Beneficios esperados

- **Experiencia tipo app nativa sin APK:** icono en pantalla de inicio y vista a pantalla completa sin compilar, firmar ni distribuir paquetes Android/iOS.
- **Máxima potencia sin sacrificar el móvil:** los modelos pesados (7B–32B+, embeddings, RAG, afinamiento `Auto v2`) siguen ejecutándose en la GPU/RAM del PC sin calentar el teléfono ni agotar su batería.
- **Coste de mantenimiento mínimo:** un único código web compartido entre escritorio, Android e iOS.
- **Privacidad configurable:** 100 % intra-LAN cuando se usa en Wi-Fi local o VPN privada, o cifrado extremo-túnel HTTPS bajo demanda con `cloudflared` y código de un solo uso.

## 5. Riesgos, coste y dependencias

- **Complejidad técnica estimada:** Baja (estimada en 1–2 sesiones de trabajo acotado).
- **Riesgos de seguridad:**
  - Exponer el servidor en LAN (`0.0.0.0` o IP privada) amplía la superficie local si no se exige autenticación obligatoria en todas las rutas sensibles y política estricta de `Origin`/CORS; debe ser siempre **opt-in explícito** y nunca el valor por defecto.
  - En Chrome Android, la instalación PWA completa exige contexto seguro (`HTTPS` o `localhost`): con `cloudflared` o Tailscale HTTPS funciona de serie; en HTTP plano sobre LAN funciona el acceso web y acceso directo a inicio, pero el Service Worker completo requeriría TLS local o proxy HTTPS/VPN.
  - El Service Worker no debe cachear payloads de `/api/*` para evitar fugas de datos locales en caché del navegador.
- **Limitación operativa:** requiere que el PC anfitrión esté encendido y con GuarIdA en ejecución (para uso 100 % autónomo sin PC, ver [`IDEA-105`](IDEA-105-ejecucion-local-android-termux-sin-apk.md)).
- **Dependencias previas:** políticas actuales de autenticación y origen (`src/guarida_manager/security/authentication.py`, `origin_policy.py`) y `GestorTunelRemoto` (`src/guarida_manager/web/tunnel.py`), ya implementadas.

## 6. Alternativas o enfoques posibles

- **Enfoque elegido (PWA + túnel `cloudflared` / modo LAN opt-in):** mínimo esfuerzo, cero binarios móviles que mantener y máximo aprovechamiento del hardware del PC.
- **Alternativa 1 — Ejecución 100 % local en Android vía Termux:** documentada en paralelo como [`IDEA-105`](IDEA-105-ejecucion-local-android-termux-sin-apk.md) para escenarios totalmente desconectados sin PC.
- **Alternativa 2 — App móvil nativa o wrapper WebView (APK):** descartada por ahora por coste de compilación, firma, mantenimiento dual y duplicación de UX.
- **Alternativa 3 — Inferencia pura en navegador móvil (WebGPU/WebLLM):** insuficiente para el GuarIdA completo (no permite lanzar `llama-server`, ejecutar Python/AST ni operar sobre carpetas locales y SQLite de gigabytes).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:**
  - Priorización por el usuario para usar GuarIdA desde móvil/tablet conectado al PC.
  - Definición previa de la política de seguridad del modo LAN opt-in (token obligatorio, expiración de sesión, QR de un solo uso y prohibición de caché SW en `/api/*`).
- **Referencias vinculadas:**
  - [`src/guarida_manager/web/tunnel.py`](../../../src/guarida_manager/web/tunnel.py)
  - [`src/guarida_manager/web/static/facil.html`](../../../src/guarida_manager/web/static/facil.html)
  - [`IDEA-105`](IDEA-105-ejecucion-local-android-termux-sin-apk.md) (ejecución 100 % local en Android vía Termux)
