// chat-outbox.js — T-116 Fase 3: BANDEJA DE SALIDA del chat (escribir sin conexión).
//
// QUÉ HACE: si al enviar NO hay red, el mensaje (texto o archivo ≤10 MB) no se pierde:
// se guarda cifrado en IndexedDB (MaquitaAlmacen, área 'chat', marca `fijo` = nunca se
// purga) y se muestra como "pendiente" con un relojito. Al volver la conexión —o cada
// 30 s, o al cargar— la cola se vacía sola: reenvía por HTTP y marca el mensaje como
// enviado (✓). Paridad con la bandeja de salida del correo.
//
// Idempotencia: sin soporte de client_id en el backend, un ítem se borra SOLO tras
// recibir 2xx; si la respuesta se perdiera, podría repetirse (caso raro y asumido). Se
// manda `client_id` igualmente por si el backend lo soporta en el futuro.
//
// Ámbito GLOBAL compartido (como el resto del chat): usa por nombre renderSingleMessage,
// currentConversationId, currentUserId, shownMessageIds, scrollToBottom, loadConversations.
// La persistencia va por window.MaquitaAlmacen / window.MaquitaCifrado (T-49).
(function (global) {
    'use strict';

    var AREA = 'chat';
    var PREFIJO = 'chat:outbox:';
    var INDICE = 'chat:outbox:__indice__';   // la almacen no lista por área: llevamos el índice aparte
    var INTERVALO_MS = 30000;
    var TOPE_ARCHIVO = 10 * 1024 * 1024;     // 10 MB (alcance acordado con Wilson)
    var _vaciando = false;

    function disponible() {
        return !!(global.MaquitaAlmacen && global.MaquitaCifrado);
    }

    function nuevoClientId() {
        return 'ob_' + Date.now() + '_' + Math.random().toString(36).slice(2, 9);
    }

    // ¿El fallo es por falta de red (y no un rechazo del servidor)?
    function esSinRed(error) {
        if (!global.navigator.onLine) return true;
        if (!error) return false;
        return error.name === 'TypeError' ||
            /network|failed to fetch|load failed|conexi/i.test(String(error.message || ''));
    }

    // ---- índice persistente (lista de clientId en cola) ----
    async function leerIndice() {
        try { return (await global.MaquitaAlmacen.leer(INDICE)) || []; }
        catch (e) { return []; }
    }
    async function guardarIndice(lista) {
        await global.MaquitaAlmacen.guardar(INDICE, lista, { area: AREA, fijo: true });
    }
    async function anadirAlIndice(clientId) {
        var ind = await leerIndice();
        if (ind.indexOf(clientId) < 0) { ind.push(clientId); await guardarIndice(ind); }
    }
    async function quitarDelIndice(clientId) {
        var ind = await leerIndice();
        var i = ind.indexOf(clientId);
        if (i >= 0) { ind.splice(i, 1); await guardarIndice(ind); }
    }

    async function guardarItem(item) {
        await global.MaquitaAlmacen.guardar(PREFIJO + item.clientId, item,
            { area: AREA, fijo: true, fecha: item.ts, estado: 'pendiente' });
        await anadirAlIndice(item.clientId);
    }
    async function borrarItem(clientId) {
        try { await global.MaquitaAlmacen.borrar(PREFIJO + clientId); } catch (e) { /* ya no estaba */ }
        await quitarDelIndice(clientId);
    }
    async function listar() {
        var ind = await leerIndice();
        var out = [];
        for (var i = 0; i < ind.length; i++) {
            try {
                var it = await global.MaquitaAlmacen.leer(PREFIJO + ind[i]);
                if (it) out.push(it);
            } catch (e) { /* ítem ilegible: se ignora */ }
        }
        return out;
    }

    function contar() { return leerIndice().then(function (l) { return l.length; }); }

    function notificar() {
        try { global.dispatchEvent(new CustomEvent('chat-outbox-cambio')); } catch (e) { /* no crítico */ }
    }

    // ---- burbuja "pendiente" en la conversación abierta ----
    function esConvActual(item) {
        return typeof currentConversationId !== 'undefined' &&
            String(item.conversationId) === String(currentConversationId);
    }
    function elemento(clientId) {
        return document.querySelector('[data-message-id="temp_outbox_' + clientId + '"]');
    }
    function pintar(item) {
        if (typeof renderSingleMessage !== 'function') return;
        if (!esConvActual(item)) return;
        var cont = document.getElementById('chatMessages');
        if (!cont) return;
        var vacio = cont.querySelector('.chat-empty-state');
        if (vacio) vacio.remove();

        var msg = {
            id: 'temp_outbox_' + item.clientId,
            content: item.content || '',
            message_type: item.tipo === 'archivo' ? (item.media_type || 'file') : 'text',
            sender_id: (typeof currentUserId !== 'undefined' ? currentUserId : null),
            created_at: new Date(item.ts).toISOString(),
            is_own_message: true,
            status: 'pending'
        };
        if (item.tipo === 'archivo') {
            msg.media = [{ url: item.dataUrl || '', nombre: item.nombre, name: item.nombre, size: item.tamanio }];
        }
        cont.insertAdjacentHTML('beforeend', renderSingleMessage(msg));
        marcarPendiente(item.clientId);
        if (typeof scrollToBottom === 'function') scrollToBottom(cont, true);
    }
    function marcarPendiente(clientId) {
        var el = elemento(clientId);
        if (!el) return;
        el.classList.add('message-encolado');
        var s = el.querySelector('.message-status');
        if (s) s.innerHTML = '<i class="fas fa-clock" title="En cola: se enviará al reconectar"></i>';
    }
    function marcarEnviado(clientId, real) {
        var el = elemento(clientId);
        if (!el) return;
        el.classList.remove('message-encolado');
        el.classList.add('message-sent');
        if (real && real.id != null) {
            el.setAttribute('data-message-id', String(real.id));
            // evita que el eco por WebSocket pinte el mismo mensaje otra vez
            try { if (typeof shownMessageIds !== 'undefined') shownMessageIds.add(String(real.id)); } catch (e) { /* ok */ }
        }
        var s = el.querySelector('.message-status');
        if (s) s.innerHTML = '✓';
    }

    // ---- envío real al vaciar ----
    async function enviarTexto(item) {
        var resp = await fetch('/api/chat/conversations/' + item.conversationId + '/messages', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({
                content: item.content,
                message_type: 'text',
                escrito_en: new Date(item.ts).toISOString(),   // T-49: hora en que se escribió
                client_id: item.clientId
            })
        });
        var data = await resp.json().catch(function () { return {}; });
        if (!(resp.ok && (data.success || data.exito))) throw new Error('rechazado ' + resp.status);
        return data.message || null;
    }

    function dataUrlABlob(dataUrl) {
        var partes = String(dataUrl).split(',');
        var mime = (partes[0].match(/:(.*?);/) || [])[1] || 'application/octet-stream';
        var bin = atob(partes[1] || '');
        var n = bin.length;
        var u8 = new Uint8Array(n);
        while (n--) u8[n] = bin.charCodeAt(n);
        return new Blob([u8], { type: mime });
    }

    async function enviarArchivo(item) {
        var blob = dataUrlABlob(item.dataUrl);
        var fd = new FormData();
        fd.append('file', blob, item.nombre || 'archivo');
        fd.append('message_type', item.media_type || 'document');
        var resp = await fetch('/api/chat/conversations/' + item.conversationId + '/messages/upload', {
            method: 'POST',
            body: fd,
            credentials: 'same-origin'
        });
        var data = await resp.json().catch(function () { return {}; });
        if (!(resp.ok && (data.success || data.exito))) throw new Error('rechazado ' + resp.status);
        return data.message || null;
    }

    async function vaciar() {
        if (_vaciando || !disponible() || !global.navigator.onLine) return;
        _vaciando = true;
        try {
            var items = await listar();
            for (var i = 0; i < items.length; i++) {
                var it = items[i];
                try {
                    var real = it.tipo === 'archivo' ? await enviarArchivo(it) : await enviarTexto(it);
                    await borrarItem(it.clientId);
                    marcarEnviado(it.clientId, real);
                    if (typeof loadConversations === 'function') loadConversations();
                } catch (e) {
                    // sigue en cola; se reintenta luego. Si no hay red, no seguir martillando.
                    if (esSinRed(e)) break;
                }
            }
        } finally {
            _vaciando = false;
            notificar();
        }
    }

    // ---- API de encolado (la llaman chat-envio.js y chat-utilidades-archivos.js) ----
    async function encolarTexto(conversationId, content, input) {
        if (!disponible() || !content) return false;
        var item = {
            clientId: nuevoClientId(),
            tipo: 'texto',
            conversationId: String(conversationId),
            content: content,
            ts: Date.now()
        };
        try { await guardarItem(item); } catch (e) { return false; }
        pintar(item);
        if (input) { input.value = ''; input.style.height = 'auto'; }
        notificar();
        if (typeof toastr !== 'undefined') toastr.info('Sin conexión: se enviará al reconectar');
        return true;
    }

    async function encolarArchivo(file, media_type) {
        if (!disponible() || !file) return false;
        if (file.size > TOPE_ARCHIVO) {
            if (typeof toastr !== 'undefined') toastr.warning('Sin conexión: el archivo supera 10 MB y no se puede dejar en cola');
            return false;
        }
        var dataUrl;
        try {
            dataUrl = await new Promise(function (res, rej) {
                var fr = new FileReader();
                fr.onload = function () { res(fr.result); };
                fr.onerror = rej;
                fr.readAsDataURL(file);
            });
        } catch (e) { return false; }

        var item = {
            clientId: nuevoClientId(),
            tipo: 'archivo',
            conversationId: String(typeof currentConversationId !== 'undefined' ? currentConversationId : ''),
            media_type: media_type || 'document',
            nombre: file.name,
            tamanio: file.size,
            dataUrl: dataUrl,
            ts: Date.now()
        };
        if (!item.conversationId) return false;
        try { await guardarItem(item); } catch (e) { return false; }
        pintar(item);
        notificar();
        if (typeof toastr !== 'undefined') toastr.info('Sin conexión: el archivo se enviará al reconectar');
        return true;
    }

    // ---- disparadores del vaciado ----
    global.addEventListener('online', function () { setTimeout(vaciar, 800); });
    setInterval(function () { if (global.navigator.onLine) vaciar(); }, INTERVALO_MS);
    global.addEventListener('load', function () {
        setTimeout(function () { if (global.navigator.onLine) vaciar(); }, 2500);
    });

    global.MaquitaOutbox = {
        encolarTexto: encolarTexto,
        encolarArchivo: encolarArchivo,
        vaciar: vaciar,
        listar: listar,
        contar: contar,
        esSinRed: esSinRed,
        disponible: disponible
    };
})(window);
