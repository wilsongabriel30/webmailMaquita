/* T-111 · Conferencia: modo «foco en quien habla» responsive. (12/11/2026)
 * Problema (prueba real): en laptops chicas, 3 participantes en mosaico quedan invasivos.
 * Solucion: cuando NO se comparte pantalla, hay 3+ participantes y la ventana es pequena,
 * se pasa a modo foco (uno grande = quien habla, el resto en miniatura). El usuario puede
 * forzar mosaico/foco con el boton que este modulo agrega a la barra.
 * Reutiliza la clase «hablando» (chat-conferencia-hablando.js) para saber quien habla.
 * Modulo aparte a proposito: NO engordar conferencia.html (regla modular). Solo lee el DOM
 * y pone/quita las clases «modo-foco» y «protagonista»; el aspecto esta en el .css. */
(function () {
    'use strict';
    var MANUAL = null;          // null = automatico; true = foco forzado; false = mosaico forzado
    var ultimoCambio = 0;
    var DWELL = 1500;           // no cambiar de protagonista mas seguido que esto (ms), para que no salte

    function grid() { return document.getElementById('grid'); }
    function hayPantalla(g) { return !!g.querySelector('.tile.pantalla'); }
    function mosaicos(g) { return g.querySelectorAll('.tile:not(.pantalla)'); }
    function ventanaPequena() { return window.innerWidth < 900 || window.innerHeight < 620; }

    function debeFoco(g) {
        if (hayPantalla(g)) return false;                 // compartir pantalla manda (modo-presentacion)
        if (mosaicos(g).length < 3) return false;         // 1-2 personas: mosaico normal
        if (MANUAL === true) return true;
        if (MANUAL === false) return false;
        return ventanaPequena();                          // automatico: solo en ventana chica
    }

    function elegirProtagonista(g) {
        var t = mosaicos(g), i;
        var actual = g.querySelector('.tile.protagonista');
        if (actual && (actual.parentNode !== g || actual.classList.contains('pantalla'))) actual = null;
        var hablando = null;
        for (i = 0; i < t.length; i++) { if (t[i].classList.contains('hablando')) { hablando = t[i]; break; } }
        var ahora = Date.now();
        if (hablando && hablando !== actual && (!actual || ahora - ultimoCambio > DWELL)) {
            ultimoCambio = ahora; return hablando;
        }
        if (actual) return actual;
        for (i = 0; i < t.length; i++) { if (t[i].id !== 'tile_local') { ultimoCambio = ahora; return t[i]; } }
        ultimoCambio = ahora; return t[0] || null;
    }

    function aplicar() {
        var g = grid(); if (!g) return;
        if (!debeFoco(g)) {
            g.classList.remove('modo-foco');
            var p = g.querySelector('.tile.protagonista'); if (p) p.classList.remove('protagonista');
            marcarBoton(g, false); return;
        }
        g.classList.add('modo-foco');
        var prot = elegirProtagonista(g), t = mosaicos(g);
        for (var i = 0; i < t.length; i++) t[i].classList.toggle('protagonista', t[i] === prot);
        marcarBoton(g, true);
    }

    function boton() {
        var b = document.getElementById('btnFoco');
        if (b) return b;
        var barra = document.querySelector('.vc-controls');
        var salir = barra && barra.querySelector('.btn-salir');
        if (!barra) return null;
        b = document.createElement('button');
        b.id = 'btnFoco'; b.className = 'btn-foco'; b.title = 'Alternar vista: foco en quien habla / mosaico';
        b.innerHTML = '<i class="fas fa-user-large"></i>';
        b.onclick = function () {
            var g = grid();
            var activo = g && g.classList.contains('modo-foco');
            MANUAL = activo ? false : true;   // invierte el estado efectivo actual
            aplicar();
        };
        if (salir) barra.insertBefore(b, salir); else barra.appendChild(b);
        return b;
    }
    function marcarBoton(g, activo) {
        var b = boton(); if (!b) return;
        b.classList.toggle('activo', !!activo);
        b.innerHTML = activo ? '<i class="fas fa-table-cells"></i>' : '<i class="fas fa-user-large"></i>';
        b.title = activo ? 'Ver en mosaico (todos iguales)' : 'Foco en quien habla';
    }

    setInterval(aplicar, 400);
    window.addEventListener('resize', aplicar);
})();
