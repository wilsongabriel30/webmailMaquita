/* Grupos de solo avisos (15/12/2026).
 *  1) Bloquea el cuadro de escribir en los grupos donde no tengo permiso y muestra el aviso.
 *  2) Aporta al panel del grupo (chat-grupo-panel.js) la sección «Quién puede escribir» y el permiso por persona.
 *  Backend: GET /escritura, PUT /grupo/solo-avisos (master), PUT /miembros/<id>/escribir (administradores).
 *  La base de datos rechaza igualmente cualquier envío sin permiso (disparador trg_chat_solo_avisos). */
(function () {
    'use strict';
    const API = '/api/chat/conversations/';
    function convActual() { try { return currentConversationId; } catch (e) { return null; } }
    function aviso(m, t) { if (window.toastr) toastr[t || 'info'](m); else if (t === 'error') alert(m); }
    async function pedir(url, op) {
        const r = await fetch(url, Object.assign({ credentials: 'same-origin' }, op || {}));
        const d = await r.json().catch(function () { return {}; });
        if (!r.ok || d.success === false) throw new Error(d.error || d.mensaje || ('Error ' + r.status));
        return d;
    }
    function put(url, cuerpo) { return pedir(url, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cuerpo) }); }

    // ------------------------------------------------------------ cuadro de escribir
    let revisada = null, pedida = 0, estado = {};
    function zona() { return document.querySelector('.chat-input-area'); }
    function aplicar(bloquear) {
        const z = zona(); if (!z) return;
        let b = document.getElementById('mqSoloAvisos');
        if (bloquear) {
            if (!b) {
                b = document.createElement('div'); b.id = 'mqSoloAvisos'; b.className = 'mq-solo-avisos';
                b.innerHTML = '<i class="fas fa-bullhorn"></i> Solo los administradores pueden escribir en este grupo.';
                z.parentNode.insertBefore(b, z);
            }
            b.hidden = false; z.style.display = 'none';
        } else {
            if (b) b.hidden = true;
            z.style.display = '';
        }
    }
    async function revisar(forzar) {
        const id = convActual();
        if (!id) { aplicar(false); pintarConferencia(null); revisada = null; return; }
        if (!forzar && Number(id) === revisada) return;
        const otra = Number(id) !== revisada;
        revisada = Number(id); const turno = ++pedida;
        if (otra) { aplicar(false); pintarConferencia(null); }
        try {
            const d = await pedir(API + id + '/escritura');
            if (turno === pedida && Number(convActual()) === Number(id)) { estado = { conv: Number(id), solo: !!d.solo_avisos, puedo: !!d.puedo_escribir, conferencia: d.conferencia || null }; aplicar(!d.puedo_escribir); pintarConferencia(d.conferencia || null); }
        } catch (e) { /* sin datos: no se bloquea; la base de datos decide */ }
    }
    setInterval(function () { revisar(false); }, 500);
    function engancharSocket() {
        const s = window._chatSocketVistos || window.chatSocket || window.socket;
        if (!s || typeof s.on !== 'function' || s.mqSoloAvisos) return;
        s.mqSoloAvisos = true;
        s.on('conversation_updated', function (d) {
            if (d && Number(d.conversation_id) === Number(convActual()) && ('solo_avisos' in d || 'puede_escribir' in d || 'admin' in d)) revisar(true);
        });
        s.on('error', function (d) {
            if (d && /solo pueden escribir/.test(d.message || '')) { aviso(d.message, 'warning'); revisar(true); }
            else if (d && d.motivo === 'conferencia_grande') aviso(d.message, 'warning');
        });
        s.on('conference_aviso', function (d) { if (d && Number(d.conversation_id) === Number(convActual())) revisar(true); });
    }
    setTimeout(engancharSocket, 3000); setTimeout(engancharSocket, 7000);

    // ------------------------------------------------------------ conferencia grande (paso 4)
    // En grupos de solo avisos la conferencia del chat no timbra a todos: el servidor publica el aviso «Unirse».
    // Solo la inicia quien puede escribir; los demás entran desde el aviso, silenciados.
    function engancharLlamadas() {
        const previa = window.iniciarConferenciaGrupal;
        if (typeof previa !== 'function' || previa.mqSoloAvisos) return;
        const nueva = function (conversationId) {
            if (estado.solo && Number(conversationId) === estado.conv) {
                if (!estado.puedo) { aviso('En este grupo solo los administradores pueden iniciar una conferencia. Cuando empiece verás el aviso «Unirse».', 'warning'); return; }
                if (estado.conferencia) { unirse(estado.conferencia); return; }
            }
            return previa.apply(this, arguments);
        };
        nueva.mqSoloAvisos = true; window.iniciarConferenciaGrupal = nueva;
    }
    setTimeout(engancharLlamadas, 1500); setTimeout(engancharLlamadas, 6000);
    function unirse(c) {
        if (typeof window.abrirVentanaConferencia === 'function')
            window.abrirVentanaConferencia('guest', c.room_id, c.room_name || 'Conferencia', estado.conv, c.tipo, '&grande=1');
    }
    function pintarConferencia(c) {
        const z = zona(); if (!z) return;
        let b = document.getElementById('mqConfGrande');
        if (!c) { if (b) b.hidden = true; return; }
        if (!b) {
            b = document.createElement('div'); b.id = 'mqConfGrande'; b.className = 'mq-conf-grande';
            z.parentNode.insertBefore(b, z);
        }
        b.innerHTML = '<i class="fas fa-video"></i><span>Conferencia del grupo en curso · ' + (c.personas || 0) +
            ' persona' + (c.personas === 1 ? '' : 's') + '</span><button type="button">Unirse</button>';
        b.querySelector('button').onclick = function () { unirse(c); };
        b.hidden = false;
    }
    setInterval(function () { if (estado.solo) revisar(true); }, 30000);

    // ------------------------------------------------------------ panel del grupo
    function seccion(g) {
        if (g.notas) return '';
        let h = '<section class="mq-gp-seccion"><h6>Quién puede escribir</h6>';
        if (g.soy_master && !g.automatico) {
            h += '<label class="mq-gp-opcion"><input type="radio" name="mqAvisos" value="0"' + (g.solo_avisos ? '' : ' checked') + '> Todos los miembros</label>' +
                 '<label class="mq-gp-opcion"><input type="radio" name="mqAvisos" value="1"' + (g.solo_avisos ? ' checked' : '') + '> Solo avisos: administradores y personas con permiso</label>';
        } else {
            h += '<p class="mq-gp-texto">' + (g.solo_avisos ? 'Solo avisos: escriben los administradores y las personas con permiso' : 'Todos los miembros') + '</p>';
        }
        if (g.automatico) h += '<p class="mq-gp-nota">Grupo automático: los miembros entran y salen solos según nómina. Quien entra ve los mensajes desde su llegada.</p>';
        return h + '</section>';
    }
    function menuMiembro(g, m) {
        if (!g.solo_avisos || m.es_admin) return '';
        return m.puede_escribir
            ? '<button type="button" data-accion="escribir" data-id="' + m.id + '" data-puede="0"><i class="fas fa-comment-slash"></i> Quitar permiso para escribir</button>'
            : '<button type="button" data-accion="escribir" data-id="' + m.id + '" data-puede="1"><i class="fas fa-comment"></i> Dar permiso para escribir</button>';
    }
    function etiqueta(g, m) { return (g.solo_avisos && !m.es_admin && m.puede_escribir) ? ' · <span class="mq-gp-admin">Puede escribir</span>' : ''; }
    async function accion(acc, b, conv, recargar) {
        try {
            if (acc === 'escribir') {
                const puede = b.dataset.puede === '1';
                await put(API + conv + '/miembros/' + b.dataset.id + '/escribir', { puede: puede });
                aviso(puede ? 'Ahora puede escribir en el grupo' : 'Ya no puede escribir en el grupo', 'success');
            }
            recargar();
        } catch (e) { aviso(e.message, 'error'); recargar(); }
    }
    async function cambiarSoloAvisos(conv, activo, recargar) {
        try { await put(API + conv + '/grupo/solo-avisos', { activo: activo }); aviso(activo ? 'El grupo ahora es de solo avisos' : 'Todos los miembros pueden escribir', 'success'); }
        catch (e) { aviso(e.message, 'error'); }
        recargar(); revisar(true);
    }
    window.mqGrupoAvisos = { seccion: seccion, menuMiembro: menuMiembro, etiqueta: etiqueta, accion: accion,
                             cambiarSoloAvisos: cambiarSoloAvisos, revisar: revisar };
})();
