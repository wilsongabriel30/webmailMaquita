# -*- coding: utf-8 -*-
"""Señalización de llamadas 1a1 (invite/accept/offer/answer/ice/hangup/reject). Extraído de manejador_websocket._registrar_eventos (líneas 1374-1503) el 28/08/2026 sin cambios.
Los manejadores se registran al llamar registrar(socketio) desde manejador_websocket._registrar_eventos()."""
from interfaces.websocket.manejador_websocket import *  # noqa: F401,F403
from interfaces.websocket.manejador_websocket import _cerrar_servicio, _obtener_servicio_chat, _ws_redis  # noqa: F401


def _destino_permitido(usuario_id, target_user_id, chat_id, evento):
    """[L-02] Relación (conversación compartida), misma organización y sin bloqueo. Fallo cerrado."""
    servicio = None
    try:
        from interfaces import relacion_chat
        servicio = _obtener_servicio_chat(auto_commit=False)
        ok, motivo = relacion_chat.puede_llamar(
            servicio._db_session, usuario_id, target_user_id, chat_id, _ws_redis)
    except Exception as exc:
        ok, motivo = False, f"error:{str(exc)[:60]}"
    finally:
        if servicio:
            _cerrar_servicio(servicio)
    if not ok:
        logger.warning("LLAMADA_RECHAZADA evento=%s de=%s a=%s motivo=%s",
                       evento, usuario_id, target_user_id, motivo)
    return ok


# ---- Un solo timbre por persona (05/11/2026) ----
# La misma persona puede tener abiertos el chat web, Raíces y Teams Maquita: la llamada suena
# en todos. Al contestar en uno, los demás deben callarse, y sus rechazos automáticos
# (ocupado, 30 s sin respuesta) no deben cortar la llamada ya contestada.
# Un solo proceso atiende el chat, así que basta con memoria.
_SONANDO = {}      # (destino, llamante) -> instante de la invitación
_CERRADA = {}      # (destino, llamante) -> (instante, 'contestada'|'rechazada')
_RECHAZO_AUTOMATICO_S = 1.5   # nadie rechaza a mano tan rápido: es un «ocupado» automático
_VIGENCIA_S = 90


def _clave(destino, llamante):
    return (str(destino), str(llamante))


def _limpiar_viejas():
    ahora = time.time()
    for d in (_SONANDO, _CERRADA):
        for k in [k for k, v in d.items() if ahora - (v[0] if isinstance(v, tuple) else v) > _VIGENCIA_S]:
            d.pop(k, None)


def _dispositivo():
    """Clase de cliente y agente de la sesión que atiende el evento (para saber quién contestó)."""
    try:
        agente = (request.environ.get('HTTP_USER_AGENT') or '')[:120]
    except Exception:
        agente = ''
    bajo = agente.lower()
    if 'maquitateams' in bajo:
        clase = 'escritorio'
    elif 'maquitamail' in bajo or 'okhttp' in bajo or 'dalvik' in bajo:
        clase = 'android'
    elif bajo:
        clase = 'navegador'
    else:
        clase = 'desconocido'
    return clase, agente


def _callar_otras_sesiones(socketio, usuario_id, llamante_id, motivo):
    """Cierra el aviso de llamada entrante en las demás sesiones de la persona."""
    try:
        socketio.emit('call_cancelled', {'from': llamante_id, 'caller_id': llamante_id, 'motivo': motivo,
                                         'llamada_id': f"llamada_{min(int(usuario_id), int(llamante_id))}_{max(int(usuario_id), int(llamante_id))}"},
                      room=f"user_{usuario_id}", skip_sid=request.sid)
    except Exception as exc:
        logger.warning("[WebRTC] no se pudo callar las otras sesiones de %s: %s", usuario_id, exc)


_MARGEN_CONTESTADA_S = 30   # la app contesta por REST y luego por socket: eso no es tardío


def _contestar_tardio(usuario_id, otro_id, llamada_id=None):
    """Devuelve el motivo si este «contestar» llega cuando el intento ya no suena; None si vale.

    Sin Redis no se puede saber: se acepta como siempre.
    """
    from interfaces.websocket import llamada_estado as _le
    if _le._r() is None:
        return None
    _lid = llamada_id or _le.actual_de_par(usuario_id, otro_id)
    if not _lid:
        return 'sin_intento_vigente'
    est = _le.obtener(_lid)
    if not est:
        return 'intento_caducado'
    estado = est.get('estado')
    if estado == 'sonando':
        return None
    if estado == 'contestada':
        try:
            hace = time.time() - float(est.get('contestada_en') or time.time())
        except (TypeError, ValueError):
            hace = 0
        return None if hace <= _MARGEN_CONTESTADA_S else 'ya_contestada_hace_%ds' % int(hace)
    return 'intento_%s' % estado


def registrar(socketio):
    # =========================================================================
    # LLAMADAS WebRTC P2P (senalizacion)
    # =========================================================================

    @socketio.on('call_invite')
    def manejar_call_invite(data):
        """Reenvia invitacion de llamada al usuario destino."""
        logger.debug("[WebRTC] call_invite destino=%s", data.get('target_user_id'))
        usuario_id = session.get('usuario_id')
        if not usuario_id:
            print(f"[WebRTC] call_invite rechazado: no autenticado")
            return
        target_user_id = data.get('target_user_id')
        if not target_user_id:
            print(f"[WebRTC] call_invite rechazado: sin target_user_id")
            return
        # [L-02] solo se llama a quien comparte conversación, de la misma organización y sin bloqueo
        if not _destino_permitido(usuario_id, target_user_id, data.get('chat_id'), 'call_invite'):
            emit('call_error', {'motivo': 'destino_no_permitido'})
            return
        print(f"[WebRTC] Emitiendo call_incoming de {usuario_id} a user_{target_user_id}")
        _limpiar_viejas()
        # Ocupado (ya en otra llamada) y limite de intentos por minuto (multisesion + app).
        from interfaces.websocket import llamada_estado as _le
        if _le.esta_ocupado(target_user_id):
            emit('call_error', {'motivo': 'ocupado'})
            return
        if _le.supera_limite(usuario_id):
            emit('call_error', {'motivo': 'demasiados_intentos'})
            return
        _SONANDO[_clave(target_user_id, usuario_id)] = time.time()
        _CERRADA.pop(_clave(target_user_id, usuario_id), None)
        # Identificador UNICO del intento + estado en Redis (para REST y aviso).
        import datetime as _dt
        _tipo_modo = data.get('tipo', 'audio')
        _sala = f"llamada_{min(int(usuario_id), int(target_user_id))}_{max(int(usuario_id), int(target_user_id))}"
        _llamada_id = _le.nuevo_id(usuario_id, target_user_id)
        _huso = _dt.timezone(_dt.timedelta(hours=-5))
        _ahora = _dt.datetime.now(_huso)
        _vence = (_ahora + _dt.timedelta(seconds=45)).isoformat()
        _de_nombre = data.get('caller_name', session.get('usuario_nombre', 'Usuario'))
        _le.crear_intento(_llamada_id, usuario_id, _de_nombre, target_user_id, _sala, _tipo_modo, data.get('chat_id'), _vence)
        _le.fijar_actual(usuario_id, target_user_id, _llamada_id)
        # Aviso de llamada entrante al telefono (app cerrada) - inerte hasta la ruta de correo (PR 491).
        try:
            from interfaces.websocket import avisos_llamada as _al
            _al.entrante(target_user_id, _llamada_id, _sala, _tipo_modo, usuario_id, _de_nombre,
                         data.get('chat_id'), _ahora.isoformat(), _vence)
        except Exception as _e:
            print(f"[aviso-llamada] {_e}")
        # Acuse al llamante con el llamada_id del intento.
        try:
            emit('call_invited', {'llamada_id': _llamada_id, 'sala': _sala, 'vence_en': _vence})
        except Exception:
            pass
        try:
            from interfaces.websocket.notificaciones_globales import avatar_usuario, emitir, URL_BASE
            _avatar = avatar_usuario(usuario_id)
        except Exception:
            _avatar, emitir, URL_BASE = None, None, 'https://mail.maquita.org'
        socketio.emit('call_incoming', {
            'caller_id': usuario_id,
            'caller_name': data.get('caller_name', session.get('usuario_nombre', 'Usuario')),
            'tipo': data.get('tipo', 'audio'),
            'modo': _tipo_modo,
            'llamada_id': _llamada_id,
            'sala': _sala,
            'chat_id': data.get('chat_id'),
            'avatar': _avatar
        }, room=f"user_{target_user_id}")
        # Canal único (app de escritorio): notificación nativa con opción de contestar
        try:
            if emitir:
                _nombre = data.get('caller_name', session.get('usuario_nombre', 'Usuario'))
                _tipo = data.get('tipo', 'audio')
                emitir([int(target_user_id)], 'llamada', _nombre,
                       ('Videollamada' if _tipo == 'video' else 'Llamada de voz') + ' entrante · toca para contestar',
                       f"{URL_BASE}/chat/llamada?role=callee&tipo={_tipo}&peer_id={usuario_id}&peer_name={_nombre}&conv={data.get('chat_id') or ''}",
                       {'origen': 'llamadas', 'avatar': _avatar,
                        # T-101: la app ofrece «contestar con vídeo», «con voz» o «rechazar»
                        'url_video': f"{URL_BASE}/chat/llamada?role=callee&tipo={_tipo}&responder=video&peer_id={usuario_id}&peer_name={_nombre}&conv={data.get('chat_id') or ''}",
                        'url_voz': f"{URL_BASE}/chat/llamada?role=callee&tipo={_tipo}&responder=voz&peer_id={usuario_id}&peer_name={_nombre}&conv={data.get('chat_id') or ''}",
                        'llamada_id': f"llamada_{min(int(usuario_id), int(target_user_id))}_{max(int(usuario_id), int(target_user_id))}",
                        'llamada': {'tipo': _tipo, 'peer_id': usuario_id, 'peer_name': _nombre, 'conversacion_id': data.get('chat_id')}})
        except Exception as _e:
            print(f"[notificaciones] llamada: {_e}")
        logger.info(f"[WebRTC] call_invite de {usuario_id} a {target_user_id}")

    @socketio.on('call_accepted')
    def manejar_call_accepted(data):
        """Notifica al llamante que la llamada fue aceptada."""
        usuario_id = session.get('usuario_id')
        logger.debug("[WebRTC] call_accepted user=%s destino=%s", usuario_id, data.get('target_user_id'))
        if not usuario_id:
            return
        target_user_id = data.get('target_user_id')
        if not target_user_id:
            return
        if not _destino_permitido(usuario_id, target_user_id, data.get('chat_id'), 'senalizacion'):
            return
        _clase, _agente = _dispositivo()
        # Contestar tardío: el intento ya no suena (terminó, se canceló o caducó). Pasaba con la app de
        # escritorio, que enviaba «contestar» minutos después y dejaba a los dos marcados «en llamada»
        # 4 h, con «ocupado» falso para la siguiente llamada (incidente 26/11/2026 11:53 -> 12:19).
        _motivo_tardio = _contestar_tardio(usuario_id, target_user_id, data.get('llamada_id'))
        if _motivo_tardio:
            print(f"[WebRTC] call_accepted IGNORADO ({_motivo_tardio}): usuario {usuario_id} a {target_user_id} desde {_clase} (sid {request.sid}; {_agente})", flush=True)
            emit('call_error', {'motivo': 'llamada_terminada'})
            return
        print(f"[WebRTC] Emitiendo call_accepted a user_{target_user_id}")
        print(f"[WebRTC] call_accepted: usuario {usuario_id} contesta a {target_user_id} desde {_clase} (sid {request.sid}; {_agente})", flush=True)
        _SONANDO.pop(_clave(usuario_id, target_user_id), None)
        _CERRADA[_clave(usuario_id, target_user_id)] = (time.time(), 'contestada')
        _callar_otras_sesiones(socketio, usuario_id, target_user_id, 'contestada_en_otro_dispositivo')
        from interfaces.websocket import llamada_estado as _le2
        from interfaces.websocket import estado_presencia as _ep2
        _lid = data.get('llamada_id') or _le2.actual_de_par(usuario_id, target_user_id)
        if _lid:
            _le2.marcar(_lid, 'contestada', {'contestada_por': usuario_id, 'contestada_en': time.time()})
        _ep2.marcar_en_llamada(usuario_id, True); _ep2.marcar_en_llamada(target_user_id, True)
        try:
            from interfaces.websocket import avisos_llamada as _al2
            if _lid: _al2.fin(usuario_id, _lid, 'contestada_en_otro_dispositivo')
        except Exception: pass
        socketio.emit('call_accepted', {
            'accepted_by': usuario_id
        }, room=f"user_{target_user_id}")

    @socketio.on('call_offer')
    def manejar_call_offer(data):
        """Reenvia SDP offer al usuario destino."""
        usuario_id = session.get('usuario_id')
        print(f"[WebRTC] call_offer de user {usuario_id} a user_{data.get('target_user_id')}")
        if not usuario_id:
            return
        target_user_id = data.get('target_user_id')
        if not target_user_id:
            return
        if not _destino_permitido(usuario_id, target_user_id, data.get('chat_id'), 'senalizacion'):
            return
        socketio.emit('call_offer', {
            'from': usuario_id,
            'sdp': data.get('sdp')
        }, room=f"user_{target_user_id}")

    @socketio.on('call_answer')
    def manejar_call_answer(data):
        """Reenvia SDP answer al usuario destino."""
        usuario_id = session.get('usuario_id')
        print(f"[WebRTC] call_answer de user {usuario_id} a user_{data.get('target_user_id')}")
        if not usuario_id:
            return
        target_user_id = data.get('target_user_id')
        if not target_user_id:
            return
        if not _destino_permitido(usuario_id, target_user_id, data.get('chat_id'), 'senalizacion'):
            return
        socketio.emit('call_answer', {
            'from': usuario_id,
            'sdp': data.get('sdp')
        }, room=f"user_{target_user_id}")

    @socketio.on('ice_candidate')
    def manejar_ice_candidate(data):
        """Reenvia ICE candidate al usuario destino."""
        usuario_id = session.get('usuario_id')
        if not usuario_id:
            return
        target_user_id = data.get('target_user_id')
        if not target_user_id:
            return
        if not _destino_permitido(usuario_id, target_user_id, data.get('chat_id'), 'senalizacion'):
            return
        print(f"[WebRTC] ice_candidate de user {usuario_id} a user_{target_user_id}")
        socketio.emit('ice_candidate', {
            'from': usuario_id,
            'candidate': data.get('candidate')
        }, room=f"user_{target_user_id}")

    @socketio.on('call_hangup')
    def manejar_call_hangup(data):
        """Notifica al otro usuario que la llamada fue colgada."""
        usuario_id = session.get('usuario_id')
        if not usuario_id:
            return
        target_user_id = data.get('target_user_id')
        if not target_user_id:
            return
        if not _destino_permitido(usuario_id, target_user_id, data.get('chat_id'), 'senalizacion'):
            return
        _SONANDO.pop(_clave(target_user_id, usuario_id), None)
        from interfaces.websocket import llamada_estado as _le2
        from interfaces.websocket import estado_presencia as _ep2
        _lid = data.get('llamada_id') or _le2.actual_de_par(usuario_id, target_user_id)
        _est = _le2.obtener(_lid) if _lid else None
        if _lid and _est and _est.get('estado') == 'sonando':
            _le2.marcar(_lid, 'cancelada', {'cancelada_por': usuario_id})
            try:
                from interfaces.websocket import avisos_llamada as _al2
                _otro = int(_est.get('a_id')) if int(_est.get('de_id', 0)) == int(usuario_id) else int(_est.get('de_id'))
                _al2.fin(_otro, _lid, 'cancelada')
            except Exception: pass
        _ep2.marcar_en_llamada(usuario_id, False); _ep2.marcar_en_llamada(target_user_id, False)
        socketio.emit('call_hangup', {
            'from': usuario_id
        }, room=f"user_{target_user_id}")
        logger.info(f"[WebRTC] call_hangup de {usuario_id} a {target_user_id}")

    @socketio.on('call_reject')
    def manejar_call_reject(data):
        """Notifica al llamante que la llamada fue rechazada."""
        usuario_id = session.get('usuario_id')
        if not usuario_id:
            return
        target_user_id = data.get('target_user_id')
        if not target_user_id:
            return
        if not _destino_permitido(usuario_id, target_user_id, data.get('chat_id'), 'senalizacion'):
            return
        clave = _clave(usuario_id, target_user_id)
        cerrada = _CERRADA.get(clave)
        if cerrada and time.time() - cerrada[0] < _VIGENCIA_S:
            # Ya contestó (o ya rechazó) en otro dispositivo: este rechazo es el de una sesión
            # que seguía sonando. No se reenvía: cortaría la llamada contestada.
            logger.info("[WebRTC] call_reject ignorado de %s a %s: ya %s", usuario_id, target_user_id, cerrada[1])
            return
        inicio = _SONANDO.get(clave)
        if inicio and time.time() - inicio < _RECHAZO_AUTOMATICO_S:
            # Rechazo inmediato = una sesión «ocupada» lo hizo sola; las demás siguen sonando.
            logger.info("[WebRTC] call_reject automático ignorado de %s a %s", usuario_id, target_user_id)
            return
        _SONANDO.pop(clave, None)
        _CERRADA[clave] = (time.time(), 'rechazada')
        _callar_otras_sesiones(socketio, usuario_id, target_user_id, 'rechazada_en_otro_dispositivo')
        from interfaces.websocket import llamada_estado as _le2
        _lid = data.get('llamada_id') or _le2.actual_de_par(usuario_id, target_user_id)
        if _lid:
            _le2.marcar(_lid, 'rechazada', {'rechazada_por': usuario_id})
            try:
                from interfaces.websocket import avisos_llamada as _al2
                _al2.fin(usuario_id, _lid, 'rechazada')
            except Exception: pass
        socketio.emit('call_rejected', {
            'rejected_by': usuario_id
        }, room=f"user_{target_user_id}")
        logger.info(f"[WebRTC] call_reject de {usuario_id} a {target_user_id}")

