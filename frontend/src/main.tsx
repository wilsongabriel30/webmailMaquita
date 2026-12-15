// Multicuenta: antes de cualquier petición, cada fetch a /api/ lleva la cuenta de esta pestaña.
import { vigilarErroresDeLaInterfaz } from './lib/erroresNavegador';
import { instalarCuentaActiva } from './lib/cuentaActiva';
instalarCuentaActiva();
import { aplicarEscala, escalaActual } from './lib/escala';
import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import "./lib/modoApp"
import "./lib/avisoColaSalida"   // 08/12/2026: avisa al cerrar si hay correo sin enviar
import "./index.css"
import "./dark-theme.css"
import "./estilos/lectura-compacta.css"
import App from "./App"
// T-49: PRIMERO se deja el caché del equipo cifrado y sin restos, y SOLO DESPUÉS se
// arrancan la cola de envío y la descarga sin conexión.
//
// El orden importa: borrar y recrear la base para que no queden restos de lo que antes se
// guardaba en claro es imposible mientras alguien la tenga abierta, y esos dos módulos la
// abren en cuanto se cargan. Por eso van con importación dinámica, después.
//
// Pase lo que pase con el cifrado, los dos se cargan: la cola de envío no puede quedarse
// sin arrancar por un asunto de higiene del disco.
import { migrarCacheACifrado, limpiarRestos } from "./lib/migracionCifrado"
import { useMailStore } from './store/mailStore'

async function prepararCacheLocal() {
  try {
    await migrarCacheACifrado()
    await limpiarRestos()
  } catch {
    /* se reintenta en el próximo arranque */
  }
}

prepararCacheLocal().finally(() => {
  import("./lib/syncQueue")
  import("./lib/descargaOffline")   // T-35: descarga proactiva del correo reciente
})

// Auto-recuperación de chunks tras un deploy: si falla la carga dinámica de un
// módulo (hash viejo en una pestaña abierta), recargar UNA vez para tomar la
// versión nueva. Guard en sessionStorage para no entrar en bucle.
window.addEventListener("vite:preloadError", (event) => {
  const key = "chunk-reload-" + window.location.pathname;
  // 13/11/2026: con un correo en redacción NO se recarga la página. Al adjuntar o abrir una parte
  // que se carga aparte, un fallo momentáneo de red recargaba todo «como un F5» y la persona veía
  // desaparecer lo que escribía. Esa parte fallará sola; el correo abierto se queda como está.
  if (useMailStore.getState().composeWindows.length > 0) return;
  if (!sessionStorage.getItem(key)) {
    sessionStorage.setItem(key, String(Date.now()));
    event.preventDefault();
    window.location.reload();
  }
});

vigilarErroresDeLaInterfaz();   // errores de la interfaz con su ubicación, a la telemetría
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)

// Register service worker for PWA / offline support
// Registro único: solo se registra una vez por sesión. Las actualizaciones
// se manejan con un banner en vez de recargas automáticas para evitar loops.
// Reset PWA install dismiss if not installed (allows re-prompt after uninstall)
if (!window.matchMedia('(display-mode: standalone)').matches) {
  const dismissed = localStorage.getItem('pwa-install-dismissed');
  if (dismissed && Date.now() - parseInt(dismissed) > 24 * 60 * 60 * 1000) {
    localStorage.removeItem('pwa-install-dismissed');
  }
}

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/webmail/sw.js")
      .then((reg) => {
        // Check for updates cada 30 min (no en cada carga)
        // Sin red o en pleno despliegue la actualización falla: no es un error (llenaba la telemetría).
        setInterval(() => { reg.update().catch(() => { /* se reintenta en la siguiente vuelta */ }); }, 30 * 60 * 1000);

        reg.addEventListener("updatefound", () => {
          const newSW = reg.installing;
          if (newSW) {
            newSW.addEventListener("statechange", () => {
              // Solo notificar si ya hay un SW activo (no es primera instalación)
              if (newSW.state === "installed" && navigator.serviceWorker.controller) {
                // Nueva version: actualizar SOLA (2026-09-01). Aviso sin boton +
                // recarga automatica; si el usuario esta escribiendo, se espera.
                const marca = window as unknown as { __swReloadScheduled?: boolean };
                if (marca.__swReloadScheduled) return;
                marca.__swReloadScheduled = true;
                if (!document.getElementById("sw-update-banner")) {
                  const aviso = document.createElement("div");
                  aviso.id = "sw-update-banner";
                  aviso.style.cssText = "position:fixed;bottom:16px;left:50%;transform:translateX(-50%);z-index:9999;background:#0078d4;color:#fff;padding:8px 20px;border-radius:6px;font:13px/1.4 Calibri,sans-serif;box-shadow:0 4px 12px rgba(0,0,0,.2)";
                  aviso.textContent = "Actualizando a la nueva versión…";
                  document.body.appendChild(aviso);
                }
                const _editing = () => {
                  // Con un correo abierto (aunque esté minimizado o el cursor esté en un botón)
                  // no se recarga: se espera a que se envíe o se cierre (13/10/2026).
                  if (useMailStore.getState().composeWindows.length > 0) return true;
                  // 12/12/2026: en la pantalla de ingreso, con algo escrito, tampoco. Al pulsar «Iniciar sesión»
                  // el foco pasa al botón, la página se recargaba a mitad del ingreso (499) y borraba usuario y
                  // clave: había que escribirlos dos veces. La versión nueva se toma al entrar.
                  if (/\/login\/?$/.test(window.location.pathname)
                      && Array.from(document.querySelectorAll("input")).some((i) => !!(i as HTMLInputElement).value)) return true;
                  const el = document.activeElement as HTMLElement | null;
                  if (!el) return false;
                  const tag = (el.tagName || "").toLowerCase();
                  return tag === "input" || tag === "textarea" || el.isContentEditable === true;
                };
                // 13/11/2026: con un correo en redacción la recarga se aplaza, pero el aviso no puede quedarse
                // para siempre en «Actualizando…»: hubo personas horas con la versión anterior (y su editor
                // sin cargar) porque tenían un borrador minimizado. Al aplazarse, el aviso se vuelve un botón.
                let _aplazado = false;
                const _ofrecerBoton = () => {
                  const aviso = document.getElementById("sw-update-banner");
                  if (!aviso || _aplazado) return;
                  _aplazado = true;
                  aviso.textContent = "Hay una versión nueva del correo. Pulse aquí para actualizar (su borrador se guarda).";
                  aviso.setAttribute("role", "button");
                  aviso.tabIndex = 0;
                  aviso.style.cursor = "pointer";
                  const recargar = () => { try { window.location.reload(); } catch { /* noop */ } };
                  aviso.addEventListener("click", recargar);
                  aviso.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") recargar(); });
                };
                const _tryReload = () => {
                  if (_editing()) { _ofrecerBoton(); setTimeout(_tryReload, 4000); return; }
                  try { window.location.reload(); } catch { /* noop */ }
                };
                setTimeout(_tryReload, 2500);
              }
            });
          }
        });
      })
      .catch(() => {});
  });
}

// Listen for SW messages (offline outbox queuing)
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.addEventListener('message', async (event) => {
    if (event.data?.type === 'queue-outbox') {
      const { addToOutbox } = await import('./lib/offlineStore');
      await addToOutbox(event.data.payload);
    }
    if (event.data?.type === 'trigger-sync') {
      const { syncAll } = await import('./lib/syncQueue');
      const result = await syncAll();
      if (result.sent > 0 || result.actions > 0) {
        window.dispatchEvent(new CustomEvent('offline-sync-complete', { detail: result }));
        window.dispatchEvent(new CustomEvent('refresh-messages'));
      }
    }
  });
}

// Escala de la interfaz (Vista → Zoom): 90 % por omisión en laptops de 1366×768.
aplicarEscala(escalaActual());
