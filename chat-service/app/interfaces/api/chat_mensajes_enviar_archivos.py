# -*- coding: utf-8 -*-
"""Mensajes: enviar CON ARCHIVOS adjuntos (multipart). Extraído de chat_mensajes_enviar.py (líneas 47-168) el 28/08/2026
sin cambios de lógica: el cuerpo del `if archivos:` pasó a enviar_con_archivos(), que devuelve (respuesta, código)."""
from interfaces.api.chat_base import *  # noqa: F401,F403


def enviar_con_archivos(conversacion_id, datos, archivos, client_id=None):
    """Guarda los adjuntos, refleja en Drive (T-18), registra huellas (T-32) y envía el mensaje con media."""
    import os
    from werkzeug.utils import secure_filename
    usuario_id = obtener_usuario_id()
    # Nota de voz (T-NV): la duracion (y la onda) llegan en el formulario; solo
    # aplican cuando el adjunto es audio. Se leen una vez para todo el mensaje.
    from interfaces.api import nota_voz
    _duracion_audio = nota_voz.leer_duracion(datos)
    _es_nota_voz = (datos.get('tipo') or '').lower() == 'voice'  # el cliente la marca como nota de voz

    # Idempotencia (app Android): si ya hay un mensaje con este identificador, se
    # devuelve sin volver a guardar los ficheros.
    if client_id:
        from interfaces.api import idempotencia_rest
        _prev = idempotencia_rest.buscar_existente(obtener_servicio_chat()._repo_mensaje, client_id)
        if _prev:
            return jsonify(idempotencia_rest.respuesta_duplicado(_prev, usuario_id)), 200
    tipo_mensaje = datos.get('tipo', 'document')
    contenido = datos.get('contenido', '').strip()

    # Guardar en la MISMA carpeta desde la que se sirven los adjuntos:
    # <servicio>/static/uploads/chat/<conversación>/ (ver interfaces/api/archivos_subidos.py).
    # 21/09/2026: aquí se guardaba en app/interfaces/web/estaticos/uploads/, que es la ruta
    # heredada de Raíces y que este servicio NO sirve: las imágenes enviadas por esta vía
    # (mensaje multipart) se subían bien pero daban 404 al mostrarse. La otra vía de subida
    # (/messages/upload, chat_adjuntos.py) siempre guardó en static/uploads y por eso sí se veía.
    base_upload = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
        'static', 'uploads', 'chat', str(conversacion_id)
    )
    os.makedirs(base_upload, exist_ok=True)

    archivos_para_servicio = []
    media_list = []
    _para_drive = []
    for archivo in archivos:
        if archivo and archivo.filename:
            filename = secure_filename(archivo.filename)
            import time
            ts = int(time.time())
            filename = f"{ts}_{filename}"
            filepath = os.path.join(base_upload, filename)
            archivo.save(filepath)
            # T-18: reflejo en el Drive (emisor y receptores), en segundo plano tras enviar
            try:
                _para_drive.append((filepath, archivo.filename))
            except NameError:
                _para_drive = [(filepath, archivo.filename)]

            # Determinar tipo de media. PRIORIDAD: el tipo que indica el
            # cliente (mensaje_type) y el MIME; la extension es ultimo recurso.
            # (Evita que un audio de voz .webm se clasifique como video, o un
            #  gif como imagen generica.)
            ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
            mime = (archivo.content_type or '').lower()
            tipo_cliente = (tipo_mensaje or '').lower()

            if tipo_cliente in ('audio', 'voice') or mime.startswith('audio/'):
                media_type = 'audio'
            elif tipo_cliente == 'gif' or ext == 'gif':
                media_type = 'image'  # los gif se muestran como imagen animada
            elif tipo_cliente == 'image' or mime.startswith('image/') or ext in ('jpg', 'jpeg', 'png', 'webp', 'bmp'):
                media_type = 'image'
            elif tipo_cliente == 'video' or mime.startswith('video/') or ext in ('mp4', 'mov', 'avi', 'mkv'):
                media_type = 'video'
            elif ext == 'webm':
                # webm sin pista clara: si el cliente no dijo video, tratar como audio
                media_type = 'video' if tipo_cliente == 'video' else 'audio'
            elif ext in ('mp3', 'ogg', 'wav', 'aac', 'm4a', 'opus'):
                media_type = 'audio'
            else:
                media_type = 'document'
            # El tipo del MENSAJE sigue al del primer archivo (coherencia UI)
            tipo_mensaje = media_type

            # URL pública servida por Nginx
            url_publica = f'/uploads/chat/{conversacion_id}/{filename}'
            tipo_mime = archivo.content_type or 'application/octet-stream'
            file_size = os.path.getsize(filepath)

            archivos_para_servicio.append({
                'ruta': url_publica,
                'nombre': archivo.filename,
                'tamanio': file_size,
                'tipo_mime': tipo_mime,
                'duracion': _duracion_audio if media_type == 'audio' else None
            })
            media_list.append({
                'file_path': url_publica,
                'file_name': archivo.filename,
                'media_type': media_type,
                'file_size': file_size,
                'mime_type': tipo_mime,
                'duration': _duracion_audio if media_type == 'audio' else None
            })

    # Usar enviar_mensaje_con_archivos para crear registros en chat_message_media
    servicio = obtener_servicio_chat()
    # T-18: Archivos del chat → Drive de cada participante (dedup en el Almacén)
    try:
        from interfaces.api.drive_chat import reflejar_en_drive
        reflejar_en_drive(conversacion_id, usuario_id, _para_drive)
        # T-32: huella SHA-256 + una sola copia física por contenido
        from interfaces.api.adjuntos_dedup import registrar_archivos as _huellas
        _huellas(conversacion_id, usuario_id, _para_drive)
    except Exception as _e:
        print(f"[drive-chat] no se pudo programar el reflejo: {_e}")
    resultado = servicio.enviar_mensaje_con_archivos(
        conversacion_id=conversacion_id,
        remitente_id=usuario_id,
        archivos=archivos_para_servicio,
        tipo_media=tipo_mensaje,
        contenido=contenido or None,
        client_id=client_id
    )

    # T-49 (multipart): hora en que se escribió, si vino de la cola sin internet.
    from interfaces.api import hora_original
    escrito_en = hora_original.leer(datos)
    _escrito_mostrar = None
    if escrito_en and resultado.exito and resultado.datos:
        _m = resultado.datos.get('mensaje') or {}
        if hora_original.guardar(g.get('db_session_chat') or obtener_gestor().session(),
                                 _m.get('id'), escrito_en):
            _escrito_mostrar = hora_original.para_mostrar(escrito_en)

    # Nota de voz: onda (waveform) en metadata, solo para audios.
    if tipo_mensaje == 'audio' and resultado.exito and resultado.datos:
        _m_audio = resultado.datos.get('mensaje') or {}
        _onda = nota_voz.leer_waveform(datos)
        if _onda:
            nota_voz.guardar_onda(g.get('db_session_chat') or obtener_gestor().session(),
                                  _m_audio.get('id'), _onda)
        # Marcar explícitamente como nota de voz (type:"voice") si el cliente lo indicó.
        if _es_nota_voz:
            nota_voz.marcar_nota_voz(g.get('db_session_chat') or obtener_gestor().session(),
                                     _m_audio.get('id'))

    # Mensajes temporales: sellar caducidad del mensaje con adjuntos, si aplica.
    if resultado.exito and resultado.datos:
        from interfaces.api import chat_temporales
        _mt = resultado.datos.get('mensaje') or {}
        chat_temporales.marcar_al_enviar(
            g.get('db_session_chat') or obtener_gestor().session(),
            conversacion_id, _mt.get('id'), _mt.get('creado_en'))

    if resultado.exito and resultado.datos:
        mensaje_data = resultado.datos.get('mensaje', {})
        mensaje_data['remitente'] = {
            'id': usuario_id,
            'nombre': session.get('usuario_nombre', 'Usuario')
        }
        mensaje_data['archivos'] = media_list
        emitir_mensaje_nuevo(conversacion_id, mensaje_data)

    response_data = {
        'exito': resultado.exito,
        'success': resultado.exito,
        'mensaje': resultado.mensaje
    }
    if resultado.datos and resultado.datos.get('mensaje'):
        msg = resultado.datos['mensaje']
        response_data['message'] = {
            'id': msg.get('id'),
            'content': msg.get('contenido'),
            'message_type': tipo_mensaje,
            'sender_id': usuario_id,
            'created_at': msg.get('creado_en'),
            'escrito_en': _escrito_mostrar,
            'is_own_message': True,
            'media': media_list
        }
    return jsonify(response_data), 200 if resultado.exito else 400
