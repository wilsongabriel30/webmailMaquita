/* =============================================================================
   T-116 · ARCHIVOS DEL CHAT: TARJETA CLICABLE + MENÚ DE 3 PUNTITOS (estilo Teams)
   -----------------------------------------------------------------------------
   ANTES: el archivo mostraba un enlace pequeño «Descargar»; había que apuntar a
   esa palabra. AHORA:
     - toda la tarjeta descarga al hacer clic (icono por tipo y tamaño), y
     - un botón «⋯» abre un menú con: Descargar, Abrir en pestaña nueva, Copiar enlace.
   window.tarjetaArchivo(ruta, nombre, tamBytes) -> HTML de la tarjeta.
   Se usa desde renderSingleMessage (chat-mensajes.js). Aspecto en el .css.
   ============================================================================= */
(function (global) {
    'use strict';

    function esc(s) {
        return String(s == null ? '' : s)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }
    function tamLegible(bytes) {
        var b = Number(bytes);
        if (!b || b < 0) return '';
        if (b < 1024) return b + ' B';
        if (b < 1024 * 1024) return (b / 1024).toFixed(0) + ' KB';
        if (b < 1024 * 1024 * 1024) return (b / 1024 / 1024).toFixed(1) + ' MB';
        return (b / 1024 / 1024 / 1024).toFixed(1) + ' GB';
    }
    function iconoPorNombre(nombre) {
        var ext = (String(nombre || '').split('.').pop() || '').toLowerCase();
        var map = {
            pdf: 'fa-file-pdf', doc: 'fa-file-word', docx: 'fa-file-word', rtf: 'fa-file-word', odt: 'fa-file-word',
            xls: 'fa-file-excel', xlsx: 'fa-file-excel', csv: 'fa-file-excel', ods: 'fa-file-excel',
            ppt: 'fa-file-powerpoint', pptx: 'fa-file-powerpoint', odp: 'fa-file-powerpoint',
            zip: 'fa-file-zipper', rar: 'fa-file-zipper', '7z': 'fa-file-zipper', gz: 'fa-file-zipper', tar: 'fa-file-zipper',
            png: 'fa-file-image', jpg: 'fa-file-image', jpeg: 'fa-file-image', gif: 'fa-file-image', webp: 'fa-file-image', svg: 'fa-file-image', bmp: 'fa-file-image',
            mp3: 'fa-file-audio', wav: 'fa-file-audio', ogg: 'fa-file-audio', m4a: 'fa-file-audio',
            mp4: 'fa-file-video', mov: 'fa-file-video', avi: 'fa-file-video', mkv: 'fa-file-video', webm: 'fa-file-video',
            txt: 'fa-file-lines', log: 'fa-file-lines',
            js: 'fa-file-code', py: 'fa-file-code', html: 'fa-file-code', css: 'fa-file-code', json: 'fa-file-code', xml: 'fa-file-code'
        };
        return map[ext] || 'fa-file';
    }

    // ruta: con barra inicial. nombre: nombre del archivo. tamBytes: opcional.
    global.tarjetaArchivo = function (ruta, nombre, tamBytes) {
        var nom = esc(nombre || 'Archivo');
        var meta = tamLegible(tamBytes);
        var icono = iconoPorNombre(nombre);
        var r = esc(ruta);
        return '<div class="mq-archivo">' +
                 '<a class="mq-archivo-main" href="' + r + '" download="' + nom + '" title="Descargar ' + nom + '">' +
                   '<span class="mq-archivo-icono"><i class="fas ' + icono + '"></i></span>' +
                   '<span class="mq-archivo-info">' +
                     '<span class="mq-archivo-nombre">' + nom + '</span>' +
                     (meta ? '<span class="mq-archivo-meta">' + meta + '</span>' : '') +
                   '</span>' +
                 '</a>' +
                 '<button type="button" class="mq-archivo-mas" title="Más opciones" ' +
                   'onclick="window.menuArchivo(event, this)" data-ruta="' + r + '" data-nombre="' + nom + '">' +
                   '<i class="fas fa-ellipsis"></i>' +
                 '</button>' +
               '</div>';
    };

    function cerrarMenu() {
        var m = document.getElementById('mqArchivoMenu');
        if (m) m.remove();
        document.removeEventListener('click', cerrarMenu, true);
        window.removeEventListener('scroll', cerrarMenu, true);
    }

    global.menuArchivo = function (ev, btn) {
        ev.preventDefault();
        ev.stopPropagation();
        cerrarMenu();
        var ruta = btn.getAttribute('data-ruta');
        var nombre = btn.getAttribute('data-nombre');
        var abs = location.origin + ruta;

        var menu = document.createElement('div');
        menu.id = 'mqArchivoMenu';
        menu.className = 'mq-archivo-menu';
        menu.innerHTML =
            '<button type="button" data-a="descargar"><i class="fas fa-download"></i> Descargar</button>' +
            '<button type="button" data-a="abrir"><i class="fas fa-up-right-from-square"></i> Abrir en pestaña nueva</button>' +
            '<button type="button" data-a="copiar"><i class="fas fa-link"></i> Copiar enlace</button>';
        document.body.appendChild(menu);

        var r = btn.getBoundingClientRect();
        var ancho = 220;
        var izq = Math.max(8, Math.min(r.left, window.innerWidth - ancho - 8));
        var arriba = r.bottom + 4;
        if (arriba + 130 > window.innerHeight) arriba = Math.max(8, r.top - 134);
        menu.style.left = izq + 'px';
        menu.style.top = arriba + 'px';

        menu.addEventListener('click', function (e) {
            var b = e.target.closest('button'); if (!b) return;
            e.stopPropagation();
            var a = b.getAttribute('data-a');
            if (a === 'descargar') {
                var al = document.createElement('a'); al.href = ruta; al.download = nombre || '';
                document.body.appendChild(al); al.click(); al.remove();
            } else if (a === 'abrir') {
                window.open(ruta, '_blank', 'noopener');
            } else if (a === 'copiar') {
                try { navigator.clipboard.writeText(abs); } catch (x) {
                    var t = document.createElement('textarea'); t.value = abs; document.body.appendChild(t); t.select();
                    try { document.execCommand('copy'); } catch (y) {} t.remove();
                }
                if (typeof global.mostrarToast === 'function') global.mostrarToast('Enlace copiado');
            }
            cerrarMenu();
        });
        setTimeout(function () {
            document.addEventListener('click', cerrarMenu, true);
            window.addEventListener('scroll', cerrarMenu, true);
        }, 0);
    };
})(window);
