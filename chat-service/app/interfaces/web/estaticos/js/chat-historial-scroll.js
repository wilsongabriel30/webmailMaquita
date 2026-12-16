/* =============================================================================
   T-115 · CARGAR MENSAJES VIEJOS AL SUBIR (paginacion hacia atras)
   -----------------------------------------------------------------------------
   PROBLEMA: al abrir una conversacion solo se piden los ultimos 50 mensajes
   (loadMessages sin beforeId) y NADA volvia a pedir los anteriores al subir.
   En chats con mas de 50 mensajes "a veces no cargaban los viejos". El backend
   y loadMessages(conv, beforeId) ya soportan ?before=; solo faltaba dispararlo.
   QUE HACE: cuando la persona sube cerca del tope del hilo, pide la tanda
   anterior (?before=<id del mas viejo en pantalla>), la antepone CONSERVANDO la
   posicion de lectura, quita cabeceras de fecha duplicadas y se detiene cuando
   ya no hay mas. Reinicia su estado al (re)abrir una conversacion.
   MODULO APARTE a proposito: no engordar chat-mensajes.js (regla modular).
   DONDE SE CARGA: plantillas/chat/index.html, despues de chat-mensajes.js
   (define loadMessages/renderMessages) y de chat-cache-pintado.js.
   ============================================================================= */
(function (global) {
    'use strict';

    var UMBRAL = 140;      // px desde el tope para empezar a pedir mas
    var cargando = false;
    var agotada = false;   // true cuando esta conversacion ya no tiene mas viejos
    var convSeguida = null;

    function cont() { return document.getElementById('chatMessages'); }
    function convActual() { return global.currentConversationId; }

    // id numerico del mensaje mas viejo pintado (ignora temporales y no numericos)
    function idMasViejo(c) {
        var els = c.querySelectorAll('.message[data-message-id]');
        for (var i = 0; i < els.length; i++) {
            var id = els[i].getAttribute('data-message-id');
            if (/^\d+$/.test(id)) return parseInt(id, 10);
        }
        return null;
    }

    // quita cabeceras de fecha repetidas (la tanda vieja y la existente pueden traer la misma)
    function quitarFechasDuplicadas(c) {
        var vistas = {};
        c.querySelectorAll('.message-date-divider').forEach(function (d) {
            var t = (d.textContent || '').trim();
            if (vistas[t]) { d.remove(); } else { vistas[t] = true; }
        });
    }

    async function cargarViejos() {
        var c = cont(); if (!c) return;
        var conv = convActual(); if (!conv) return;

        // reinicio al cambiar de conversacion
        if (conv !== convSeguida) { convSeguida = conv; agotada = false; cargando = false; }

        if (cargando || agotada) return;
        if (c.scrollTop > UMBRAL) return;
        var oid = idMasViejo(c); if (!oid) return;
        if (typeof loadMessages !== 'function') return;

        cargando = true;
        var altoAntes = c.scrollHeight;
        var nAntes = c.querySelectorAll('.message').length;
        try {
            await loadMessages(conv, oid);
        } catch (e) { /* si falla, se reintenta en el proximo scroll */ }

        // conservar la posicion de lectura: lo antepuesto agrego alto por arriba
        var delta = c.scrollHeight - altoAntes;
        if (delta > 0) c.scrollTop += delta;

        var nDespues = c.querySelectorAll('.message').length;
        if (nDespues <= nAntes) agotada = true;   // no llego nada nuevo => no hay mas
        quitarFechasDuplicadas(c);
        cargando = false;

        // si seguimos arriba y hay mas, encadenar otra tanda
        if (!agotada && c.scrollTop <= UMBRAL) setTimeout(cargarViejos, 60);
    }

    function enganchar() {
        var c = cont();
        if (!c || c.__mqHistorial) return;
        c.__mqHistorial = true;
        c.addEventListener('scroll', function () {
            if (c.scrollTop <= UMBRAL) cargarViejos();
        }, { passive: true });
    }

    document.addEventListener('DOMContentLoaded', enganchar);
    var intentos = 0;
    var reloj = setInterval(function () { enganchar(); if (++intentos > 25) clearInterval(reloj); }, 500);

    global.MaquitaHistorial = { cargarViejos: cargarViejos };   // para pruebas
})(window);
