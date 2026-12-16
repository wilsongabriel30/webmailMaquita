# -*- coding: utf-8 -*-
"""
Punto de entrada de la API del chat (bp_chat). PARTIDO el 28/08/2026 en módulos por responsabilidad:
#   chat_base.py  (1-155): Blueprint bp_chat, imports comunes, sesión de BD, autenticación y utilidades
#   chat_conversaciones.py  (156-541): Conversaciones: listar, detalle, directa, crear grupo
#   chat_mensajes.py  (542-1363): Mensajes: listar, enviar, editar, eliminar, limpiar, marcar leído
#   chat_adjuntos.py  (1364-1689): Adjuntos: subida de archivos, ubicación, contacto, GIF
#   chat_reacciones.py  (1690-1858): Reacciones a mensajes
#   chat_participantes.py  (1859-1990): Participantes de grupos: agregar, quitar, salir
#   chat_presencia_bloqueos.py  (1991-2183): Presencia en línea y bloqueos
#   chat_usuarios.py  (2184-2438): Búsqueda de usuarios, trabajadores activos, no leídos
#   chat_acciones.py  (2439-2621): Acciones en conversación (escribiendo, grabando…)
#   chat_reenvio_fijados.py  (2622-2779): Reenviar, fijar/desfijar, marcar todo leído, fijados
#   chat_llamadas.py  (2780-3030): Token LiveKit/TURN e historial de llamadas
#   chat_grabaciones.py  (3031-3253): Grabación de llamadas (LiveKit Egress)
#   chat_archivar_admin.py  (3254-3389): Archivar/vaciar/eliminar conversación y panel admin
#   chat_buscar.py  (3390-3456): Búsqueda de mensajes
Copia íntegra previa: /root/backups-chat/controlador_chat.py.20260828-0935
Todo lo que antes se importaba desde aquí (bp_chat, obtener_servicio_chat, obtener_usuario_id, requiere_autenticacion,
_livekit_jwt, …) sigue disponible: se reexporta desde los módulos.
"""
from interfaces.api.chat_base import *  # noqa: F401,F403
from interfaces.api.chat_base import bp_chat, obtener_servicio_chat, obtener_usuario_id, requiere_autenticacion, obtener_foto_usuario_con_fallback  # noqa: F401
# Registrar las rutas de cada módulo (el orden es el del archivo original)
import interfaces.api.chat_conversaciones  # noqa: F401,E402
import interfaces.api.chat_mensajes  # noqa: F401,E402
import interfaces.api.chat_respuesta_rapida  # noqa: F401,E402  (T-95: respuesta rápida desde la notificación)
import interfaces.api.chat_archivos_lista  # noqa: F401,E402  (T-101: lista de archivos por conversación y general)
import interfaces.api.archivos_mismo_nombre  # noqa: F401,E402  (T-101: aviso de archivo con el mismo nombre)
import interfaces.api.contadores_app  # noqa: F401,E402  (T-101: contadores de no leídos y llamadas perdidas)
import interfaces.api.preferencias_app  # noqa: F401,E402  (T-101: preferencias por persona: tono, volumen, tema)
import interfaces.api.chat_adjuntos  # noqa: F401,E402
import interfaces.api.chat_reacciones  # noqa: F401,E402
import interfaces.api.chat_participantes  # noqa: F401,E402
import interfaces.api.chat_presencia_bloqueos  # noqa: F401,E402
import interfaces.api.chat_usuarios  # noqa: F401,E402
import interfaces.api.chat_acciones  # noqa: F401,E402
import interfaces.api.chat_reenvio_fijados  # noqa: F401,E402
import interfaces.api.chat_llamadas  # noqa: F401,E402
import interfaces.api.chat_estado  # noqa: F401,E402  (T-48 estados de presencia)
import interfaces.api.chat_favoritos  # noqa: F401,E402  (T-50 conversaciones favoritas)
import interfaces.api.llamadas_seccion_api  # noqa: F401,E402  (T-46: sección Llamadas)
import interfaces.api.chat_grabaciones  # noqa: F401,E402
import interfaces.api.chat_archivar_admin  # noqa: F401,E402
import interfaces.api.chat_buscar  # noqa: F401,E402
import interfaces.api.chat_novedades  # noqa: F401,E402  (Punto 2: novedades solo lectura + marcar entregado, app Android)
import interfaces.api.chat_estados  # noqa: F401,E402  (estados/historias, 13/11/2026)
import interfaces.api.chat_temporales_rutas  # noqa: F401,E402  (mensajes temporales que se borran solos, 13/11/2026)
import interfaces.api.avisos_app  # noqa: F401,E402  (canal de avisos propio del chat: alta/baja del teléfono, 17/11/2026)
import interfaces.api.llamadas_app  # noqa: F401,E402  (llamadas: estado/aceptar/rechazar por REST, 13/11/2026)
import interfaces.api.silenciar_rutas  # noqa: F401,E402  (silenciar conversación 8h/1semana/siempre, 13/11/2026)
import interfaces.api.mensajes_ocultos  # noqa: F401,E402  (eliminar para mí, 13/11/2026)
import interfaces.api.nombre_mostrar_rutas  # noqa: F401,E402  (nombre para mostrar, 13/11/2026)
# Asegurar (idempotente) las tablas de estados al arrancar; si fallara, el resto del chat sigue.
try:
    from interfaces.api.chat_estados import asegurar_tablas as _asegurar_estados
    _asegurar_estados()
except Exception as _e_est:
    print(f"[estados] no se pudieron asegurar las tablas al arrancar: {_e_est}")
try:
    from interfaces.api.mensajes_ocultos import asegurar_tabla as _asegurar_ocultos
    _asegurar_ocultos()
except Exception as _e_oc:
    print(f"[ocultos] no se pudo asegurar la tabla al arrancar: {_e_oc}")
try:
    from interfaces.api.nombre_mostrar import asegurar_tabla as _asegurar_nombre
    _asegurar_nombre()
except Exception as _e_nm:
    print(f"[nombre-mostrar] no se pudo asegurar la tabla al arrancar: {_e_nm}")
from interfaces.api.chat_llamadas import _livekit_jwt, _turn_ice_servers  # noqa: F401,E402  (los usan otros módulos)
from interfaces.api.chat_grabaciones import _egress_twirp, _usuario_en_sala  # noqa: F401,E402
from interfaces.api.chat_reenvio_fijados import _conv_de_mensaje  # noqa: F401,E402
from interfaces.api.chat_archivar_admin import _es_master  # noqa: F401,E402
