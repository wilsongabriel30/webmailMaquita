// Sumar a alguien a una conferencia en marcha (12/11/2026).
// Usa el mismo buscador que la llamada de dos (LlamadaAgregar) y el evento `conference_add` del servidor:
// la persona recibe el timbre de llamada grupal y entra a esta misma sala. Cualquiera de los reunidos puede hacerlo.
(function (global) {
  'use strict';

  function yaDentro() {
    return Array.from(document.querySelectorAll('[id^="tile_"]'))
      .map(function (t) { return t.id.slice(5); })
      .filter(function (i) { return /^\d+$/.test(i); });
  }

  function aviso(texto) {
    var a = document.getElementById('avisoAgregar');
    if (!a) {
      a = document.createElement('div');
      a.id = 'avisoAgregar';
      a.className = 'agregar-resultado';
      document.body.appendChild(a);
    }
    a.textContent = texto;
    a.classList.add('visible');
    clearTimeout(aviso.t);
    aviso.t = setTimeout(function () { a.classList.remove('visible'); }, 6000);
  }

  var pendiente = '';
  var escucha = false;
  var MOTIVOS = {
    sin_sala: 'La llamada ya no está activa en el servidor. Cuelga y vuelve a llamar.',
    no_autorizado: 'No puedes sumar personas a esta llamada.',
    nadie_que_agregar: 'Esa persona ya está en la llamada.'
  };

  function agregar() {
    if (!global.LlamadaAgregar || typeof est === 'undefined') return;
    var socket = est.socket;
    if (!socket || !socket.connected) { aviso('Sin conexión para invitar. Inténtalo de nuevo.'); return; }
    if (!escucha) {
      escucha = true;
      socket.on('conference_add_result', function (r) {
        aviso(r && r.ok ? 'Llamando a ' + (pendiente || 'la persona') + '…' : (MOTIVOS[r && r.motivo] || 'No se pudo invitar.'));
      });
    }
    global.LlamadaAgregar.abrir({
      aviso: 'Se llamará a quien elijas para que entre a esta llamada.',
      yaDentro: yaDentro(),
      alInvitar: function (_sala, invitados, persona) {
        pendiente = (persona && (persona.nombre || persona.name)) || '';
        socket.emit('conference_add', { room_id: ROOM, participants: invitados, tipo: est.camOn ? 'video' : 'audio' });
      }
    });
  }

  global.agregarAConferencia = agregar;
})(window);
