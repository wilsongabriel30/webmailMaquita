/* Chat institucional - Timbre y aviso del sistema para las llamadas entrantes (2026-11-25).
 * Lo usa chat-llamadas.js. Un solo contexto de audio, que se desbloquea con el primer clic o
 * tecla en la página (los navegadores dejan mudo el audio hasta que la persona interactúa),
 * un tono audible, aviso del sistema y título parpadeante cuando la pestaña no está a la vista. */
(function () {
    'use strict';

    var ctx = null, intervalo = null, parpadeo = null, tituloOriginal = null, avisoSistema = null;
    var VOLUMEN = 0.35;

    function contexto() {
        if (ctx) return ctx;
        var Clase = window.AudioContext || window.webkitAudioContext;
        if (!Clase) return null;
        try { ctx = new Clase(); } catch (e) { ctx = null; }
        return ctx;
    }

    function desbloquear() {
        var c = contexto();
        if (c && c.state === 'suspended') { try { c.resume().catch(function () {}); } catch (e) { /* sin audio */ } }
        pedirPermisoDeAvisos();
    }

    function pedirPermisoDeAvisos() {
        try {
            if (!('Notification' in window) || Notification.permission !== 'default') return;
            if (pedirPermisoDeAvisos.hecho) return;
            pedirPermisoDeAvisos.hecho = true;
            var r = Notification.requestPermission(function () {});
            if (r && typeof r.catch === 'function') r.catch(function () {});
        } catch (e) { /* el navegador no lo permite */ }
    }

    function unTimbrazo(volumen) {
        var c = contexto();
        if (!c) return;
        if (c.state === 'suspended') { try { c.resume().catch(function () {}); } catch (e) { /* sigue mudo hasta el primer clic */ } }
        var t = c.currentTime;
        [[0, 0.4], [0.55, 0.95]].forEach(function (seg) {
            [523.25, 659.25].forEach(function (f) {
                var o = c.createOscillator(), g = c.createGain();
                o.type = 'sine'; o.frequency.value = f; o.connect(g); g.connect(c.destination);
                g.gain.setValueAtTime(0, t + seg[0]); g.gain.linearRampToValueAtTime(volumen, t + seg[0] + 0.03);
                g.gain.setValueAtTime(volumen, t + seg[1] - 0.05); g.gain.linearRampToValueAtTime(0, t + seg[1]);
                o.start(t + seg[0]); o.stop(t + seg[1] + 0.05);
            });
        });
    }

    /** Empieza a sonar. [sigue] se consulta antes de cada timbrazo; si devuelve false, calla. */
    function sonar(sigue, volumen) {
        callar();
        var v = typeof volumen === 'number' ? volumen : VOLUMEN;
        var paso = function () {
            if (typeof sigue === 'function' && !sigue()) { callar(); return; }
            try { unTimbrazo(v); } catch (e) { /* sin audio */ }
        };
        paso();
        intervalo = setInterval(paso, 3000);
    }

    function callar() {
        if (intervalo) { clearInterval(intervalo); intervalo = null; }
    }

    /** Aviso del sistema y título parpadeante; solo cuando la pestaña no está a la vista. */
    function avisar(titulo, texto) {
        quitarAviso();
        if (!document.hidden && document.hasFocus()) return;
        tituloOriginal = document.title;
        var alterno = false;
        parpadeo = setInterval(function () {
            alterno = !alterno;
            document.title = alterno ? '📞 ' + titulo : tituloOriginal;
        }, 1000);
        try {
            if ('Notification' in window && Notification.permission === 'granted') {
                avisoSistema = new Notification(titulo, { body: texto || '', tag: 'llamada-chat-maquita', requireInteraction: true, renotify: true });
                avisoSistema.onclick = function () { try { window.focus(); } catch (e) {} quitarAviso(); };
            }
        } catch (e) { avisoSistema = null; }
    }

    function quitarAviso() {
        if (parpadeo) { clearInterval(parpadeo); parpadeo = null; }
        if (tituloOriginal !== null) { document.title = tituloOriginal; tituloOriginal = null; }
        if (avisoSistema) { try { avisoSistema.close(); } catch (e) {} avisoSistema = null; }
    }

    ['pointerdown', 'keydown', 'touchstart'].forEach(function (ev) {
        document.addEventListener(ev, desbloquear, { capture: true, passive: true });
    });

    window.ChatTimbre = { sonar: sonar, callar: callar, avisar: avisar, quitarAviso: quitarAviso };
})();
