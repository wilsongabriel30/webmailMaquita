/* ============================================================================
 * T-45 · Comportamiento del look Teams en la conversación (01/09/2026).
 * Trabaja sobre los mensajes ya pintados, sin tocar el motor del chat:
 *   1. agrupa mensajes seguidos de la misma persona (≤ 5 min);
 *   2. pinta GIGANTE los mensajes que son solo emojis;
 *   3. pone separadores de día («Hoy», «Ayer», fecha) y «Leído por última vez»;
 *   4. muestra la mini-barra de reacciones al pasar el mouse;
 *   5. convierte :) :D <3 al escribir;
 *   6. activa el corrector ortográfico en español en la caja (T-45 punto 8).
 * ========================================================================== */
(function () {
    'use strict';

    var MINUTOS_AGRUPAR = 5;
    var REACCIONES = ['👍', '❤️', '😆', '😮', '😢'];
    var SOLO_EMOJIS = /^(?:[\p{Extended_Pictographic}️‍\u{1F3FB}-\u{1F3FF}]|\s){1,8}$/u;

    function fecha(el) {
        var t = el.getAttribute('data-creado') || '';
        var d = t ? new Date(t) : null;
        if (d && !isNaN(d)) return d;
        var meta = el.querySelector('.message-meta');
        return meta ? new Date() : null;   // sin dato fiable: no se agrupa por tiempo
    }

    function etiquetaDia(d) {
        var hoy = new Date(); hoy.setHours(0, 0, 0, 0);
        var dia = new Date(d); dia.setHours(0, 0, 0, 0);
        var difDias = Math.round((hoy - dia) / 86400000);
        if (difDias === 0) return 'Hoy';
        if (difDias === 1) return 'Ayer';
        return dia.toLocaleDateString('es-EC', { weekday: 'long', day: 'numeric', month: 'long' });
    }

    function esSoloEmoji(el) {
        var t = el.querySelector('.message-text');
        if (!t || el.querySelector('.message-media, .message-file')) return false;
        var texto = (t.textContent || '').trim();
        if (!texto || texto.length > 12) return false;
        try { return SOLO_EMOJIS.test(texto); } catch (e) { return false; }
    }

    function quienEnvia(el) {
        if (el.classList.contains('sent')) return 'yo';
        var n = el.querySelector('.message-sender');
        return n ? n.textContent.trim() : (el.getAttribute('data-sender') || 'otro');
    }

    function esPropio(el) { return el.classList.contains('sent'); }
    function esTexto(el) {
        return !!el.querySelector('.message-text') && !el.querySelector('.message-media, .message-file, .mq-archivo, img');
    }

    // Menu "Mas opciones" (como Teams) para CUALQUIER mensaje: responder, copiar vinculo,
    // editar (solo propio y de texto) y eliminar (solo propio). Reusa las funciones del motor del chat.
    function cerrarMenuMensaje() {
        var m = document.getElementById('mq-menu-mensaje');
        if (m) m.remove();
        document.removeEventListener('click', cerrarMenuMensaje, true);
        window.removeEventListener('resize', cerrarMenuMensaje);
    }
    function menuMensaje(el, id, ancla) {
        cerrarMenuMensaje();
        var propio = esPropio(el), texto = esTexto(el);
        var items = [];
        items.push({ ic: 'fa-reply', txt: 'Responder', fn: function () { if (window.responderMensaje) window.responderMensaje(Number(id)); } });
        items.push({ ic: 'fa-share', txt: 'Reenviar', fn: function () { abrirReenviar(id); } });
        items.push({ ic: 'fa-link', txt: 'Copiar vínculo', fn: function () { copiarVinculo(id); } });
        items.push({ ic: 'fa-thumbtack', txt: 'Anclar', fn: function () { anclarMensaje(id); } });
        if (propio && texto) items.push({ ic: 'fa-pen', txt: 'Editar', fn: function () { editarMensaje(el, id); } });
        if (propio) items.push({ ic: 'fa-trash', txt: 'Eliminar', peligro: true, fn: function () { eliminarMensaje(el, id); } });
        var menu = document.createElement('div');
        menu.id = 'mq-menu-mensaje';
        menu.className = 'mq-menu-mensaje';
        menu.innerHTML = items.map(function (it, i) {
            return '<button type="button" data-i="' + i + '" class="' + (it.peligro ? 'mq-peligro' : '') + '">' +
                   '<i class="fas ' + it.ic + '"></i><span>' + it.txt + '</span></button>';
        }).join('');
        document.body.appendChild(menu);
        var r = ancla.getBoundingClientRect();
        var w = menu.offsetWidth || 190, h = menu.offsetHeight || 44;
        var left = Math.min(r.left, window.innerWidth - w - 8);
        var top = r.bottom + 4;
        if (top + h > window.innerHeight - 8) top = Math.max(8, r.top - h - 4);
        menu.style.left = Math.max(8, left) + 'px';
        menu.style.top = top + 'px';
        menu.addEventListener('click', function (ev) {
            var b = ev.target.closest('button'); if (!b) return;
            ev.preventDefault(); ev.stopPropagation();
            var it = items[Number(b.dataset.i)];
            cerrarMenuMensaje();
            if (it && it.fn) it.fn();
        });
        setTimeout(function () {
            document.addEventListener('click', cerrarMenuMensaje, true);
            window.addEventListener('resize', cerrarMenuMensaje);
        }, 0);
    }
    function copiarVinculo(id) {
        var conv = window.currentConversationId || '';
        var url = location.origin + location.pathname + (conv ? '?conv=' + conv : '') + '#msg-' + id;
        var ok = function () { if (window.toastr) toastr.success('Vínculo copiado'); };
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(url).then(ok, function () { copiaManual(url, ok); });
        else copiaManual(url, ok);
    }
    function copiaManual(txt, ok) {
        try { var t = document.createElement('textarea'); t.value = txt; t.style.position = 'fixed'; t.style.opacity = '0'; document.body.appendChild(t); t.select(); document.execCommand('copy'); t.remove(); ok(); }
        catch (e) { if (window.toastr) toastr.info(txt); }
    }
    function editarMensaje(el, id) {
        var t = el.querySelector('.message-text');
        window.selectedMessageId = id;
        window.selectedMessageContent = t ? t.textContent.trim() : '';
        if (window.openEditMessageModal) window.openEditMessageModal();
    }
    function eliminarMensaje(el, id) {
        var t = el.querySelector('.message-text');
        window.selectedMessageId = id;
        window.selectedMessageContent = t ? t.textContent.trim() : '';
        if (window.confirmDeleteMessage) window.confirmDeleteMessage();
    }

    function anclarMensaje(id) {
        fetch('/api/chat/messages/' + id + '/pin', { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin' })
            .then(function (r) { return r.json().catch(function () { return {}; }).then(function (d) { return { ok: r.ok, d: d }; }); })
            .then(function (res) {
                if (res.ok && res.d && res.d.success) { if (window.toastr) toastr.success('Mensaje anclado'); }
                else { if (window.toastr) toastr.info((res.d && res.d.mensaje) || 'No se pudo anclar'); }
            })
            .catch(function () { if (window.toastr) toastr.error('Error al anclar'); });
    }

    function listaConversaciones() {
        try { if (typeof conversations !== 'undefined' && Array.isArray(conversations)) return conversations; } catch (e) {}
        return Array.isArray(window.conversations) ? window.conversations : [];
    }
    function nombreConv(conv) {
        return conv.name || (conv.other_user ? conv.other_user.name : null) || conv.title || ('Chat ' + conv.id);
    }
    function inicialesConv(n) {
        var pz = (n || '?').trim().split(/\s+/);
        return (((pz[0] ? pz[0][0] : '') + (pz[1] ? pz[1][0] : '')).toUpperCase()) || '?';
    }
    function abrirReenviar(id) {
        cerrarMenuMensaje();
        var viejo = document.getElementById('mq-reenviar-overlay');
        if (viejo) viejo.remove();
        var ov = document.createElement('div');
        ov.id = 'mq-reenviar-overlay';
        ov.className = 'mq-reenviar-overlay';
        ov.innerHTML =
            '<div class="mq-reenviar-caja">' +
              '<div class="mq-reenviar-cab"><strong>Reenviar a…</strong>' +
                '<button type="button" class="mq-reenviar-x" title="Cerrar">&times;</button></div>' +
              '<input type="text" class="mq-reenviar-buscar" placeholder="Buscar conversación…" autocomplete="off">' +
              '<div class="mq-reenviar-lista"></div>' +
            '</div>';
        document.body.appendChild(ov);
        var lista = ov.querySelector('.mq-reenviar-lista');
        var inp = ov.querySelector('.mq-reenviar-buscar');
        function pintar(filtro) {
            var fs = (filtro || '').toLowerCase();
            var convs = listaConversaciones().filter(function (c) { return nombreConv(c).toLowerCase().indexOf(fs) >= 0; });
            if (!convs.length) { lista.innerHTML = '<div class="mq-reenviar-vacio">Sin conversaciones</div>'; return; }
            lista.innerHTML = '';
            convs.forEach(function (c) {
                var nom = nombreConv(c);
                var it = document.createElement('button');
                it.type = 'button'; it.className = 'mq-reenviar-item';
                it.innerHTML = '<span class="mq-reenviar-ini">' + inicialesConv(nom) + '</span><span class="mq-reenviar-nom"></span>';
                it.querySelector('.mq-reenviar-nom').textContent = nom;
                it.addEventListener('click', function () { hacerReenvio(id, c.id, nom, ov); });
                lista.appendChild(it);
            });
        }
        inp.addEventListener('input', function () { pintar(inp.value); });
        ov.addEventListener('click', function (e) { if (e.target === ov) ov.remove(); });
        ov.querySelector('.mq-reenviar-x').addEventListener('click', function () { ov.remove(); });
        document.addEventListener('keydown', function esc(e) { if (e.key === 'Escape') { ov.remove(); document.removeEventListener('keydown', esc); } });
        pintar('');
        setTimeout(function () { try { inp.focus(); } catch (e) {} }, 30);
    }
    function hacerReenvio(mensajeId, convDestino, nom, ov) {
        fetch('/api/chat/messages/' + mensajeId + '/forward', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin', body: JSON.stringify({ conversation_id: convDestino })
        }).then(function (r) { return r.json().catch(function () { return {}; }).then(function (d) { return { ok: r.ok, d: d }; }); })
          .then(function (res) {
            if (res.ok && res.d && res.d.success) { if (window.toastr) toastr.success('Reenviado a ' + nom); if (ov) ov.remove(); }
            else { if (window.toastr) toastr.error((res.d && res.d.mensaje) || 'No se pudo reenviar'); }
          }).catch(function () { if (window.toastr) toastr.error('Error al reenviar'); });
    }

    function barraReacciones(el) {
        if (el.querySelector('.mq-barra-reacciones')) return;
        var id = el.getAttribute('data-message-id');
        if (!id) return;
        var barra = document.createElement('div');
        barra.className = 'mq-barra-reacciones';
        barra.innerHTML = REACCIONES.map(function (e) {
            return '<button type="button" title="Reaccionar ' + e + '" data-emoji="' + e + '">' + e + '</button>';
        }).join('')
            + '<button type="button" class="mq-br-mas" title="Más emojis" data-mas="1">➕</button>'
            + '<span class="mq-br-sep"></span>'
            + '<button type="button" class="mq-br-opciones" title="Más opciones" data-opciones="1"><i class="fas fa-ellipsis"></i></button>';
        barra.addEventListener('click', function (ev) {
            var b = ev.target.closest('button'); if (!b) return;
            ev.preventDefault(); ev.stopPropagation();
            if (b.dataset.opciones) { menuMensaje(el, id, b); return; }
            if (b.dataset.mas) {
                if (typeof window.toggleReactionPicker === 'function') window.toggleReactionPicker(Number(id), ev);
                return;
            }
            if (typeof window.addReaction === 'function') window.addReaction(Number(id), b.dataset.emoji);
            else if (typeof window.handleReactionClick === 'function') window.handleReactionClick(Number(id), b.dataset.emoji);
        });
        el.appendChild(barra);
    }

    function repasar() {
        var cont = document.getElementById('chatMessages');
        if (!cont) return;
        var mensajes = Array.prototype.slice.call(cont.querySelectorAll('.message'));
        var anterior = null, diaAnterior = '';
        mensajes.forEach(function (el) {
            // separador de día
            var d = fecha(el);
            if (d) {
                var dia = etiquetaDia(d);
                if (dia !== diaAnterior) {
                    var previo = el.previousElementSibling;
                    if (!previo || !previo.classList.contains('mq-separador')) {
                        var sep = document.createElement('div');
                        sep.className = 'mq-separador'; sep.textContent = dia;
                        el.parentNode.insertBefore(sep, el);
                    }
                    diaAnterior = dia;
                }
            }
            // agrupación con el anterior
            if (anterior && quienEnvia(anterior) === quienEnvia(el)) {
                var da = fecha(anterior), de = fecha(el);
                var seguidos = (!da || !de) ? true : (Math.abs(de - da) <= MINUTOS_AGRUPAR * 60000);
                el.classList.toggle('mq-agrupado', seguidos);
            } else {
                el.classList.remove('mq-agrupado');
            }
            el.classList.toggle('mq-solo-emoji', esSoloEmoji(el));
            barraReacciones(el);
            anterior = el;
        });
    }
    window.mqRepasarConversacion = repasar;

    // Se repasa cuando cambian los mensajes (sin tocar el motor del chat)
    function observar() {
        var cont = document.getElementById('chatMessages');
        if (!cont || cont.__mqObservado) return;
        cont.__mqObservado = true;
        var pendiente = null;
        new MutationObserver(function () {
            clearTimeout(pendiente);
            pendiente = setTimeout(repasar, 60);
        }).observe(cont, { childList: true, subtree: false });
        repasar();
    }

    // Caja de escribir: corrector en español (T-45 punto 8) y atajos de emoji
    var ATAJOS = [[/(^|\s):\)/g, '$1🙂'], [/(^|\s):D/g, '$1😄'], [/(^|\s):\(/g, '$1🙁'],
                  [/(^|\s);\)/g, '$1😉'], [/(^|\s)<3/g, '$1❤️'], [/(^|\s):p/gi, '$1😛']];
    function prepararCaja() {
        var caja = document.getElementById('messageInput');
        if (!caja || caja.__mqTeams) return;
        caja.__mqTeams = true;
        caja.setAttribute('spellcheck', 'true');
        caja.setAttribute('lang', 'es');
        caja.setAttribute('autocorrect', 'on');
        caja.addEventListener('input', function () {
            var v = caja.value, n = v;
            ATAJOS.forEach(function (a) { n = n.replace(a[0], a[1]); });
            if (n !== v) {
                var pos = caja.selectionStart + (n.length - v.length);
                caja.value = n;
                try { caja.setSelectionRange(pos, pos); } catch (e) {}
            }
        });
    }

    function iniciar() { observar(); prepararCaja(); }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
    else iniciar();
    setInterval(function () { observar(); prepararCaja(); }, 3000);   // por si la vista se rehace
})();
