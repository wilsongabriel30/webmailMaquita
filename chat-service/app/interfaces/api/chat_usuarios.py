# -*- coding: utf-8 -*-
"""Búsqueda de usuarios, trabajadores activos, no leídos.
Extraído de controlador_chat.py (líneas 2184-2438) el 28/08/2026 sin cambios en las rutas. Las rutas se registran en
bp_chat al importar este módulo (lo hace controlador_chat.py, que sigue siendo el punto de entrada)."""
from interfaces.api.chat_base import *  # noqa: F401,F403  (bp_chat, request, jsonify, servicio, autenticación…)

# =============================================================================
# BUSQUEDA
# =============================================================================

@bp_chat.route('/search/users', methods=['GET'])
@bp_chat.route('/users/search', methods=['GET'])  # Alias ingles
@bp_chat.route('/usuarios/buscar', methods=['GET'])  # Alias español
@requiere_autenticacion
def buscar_usuarios():
    """
    Busca usuarios para iniciar conversacion.

    Query params:
        q: string (query de busqueda)
        limit: int (default 20)

    Response:
        {
            "success": true,
            "users": [...]
        }
    """
    try:
        query = request.args.get('q', '').strip()
        limite = request.args.get('limit', 20, type=int)

        if len(query) < 2:
            return jsonify({
                'success': True,
                'exito': True,
                'users': [],
                'usuarios': []
            }), 200

        # Buscar en la tabla de usuarios
        # IMPORTANTE: Reutilizar la sesión del servicio para evitar agotar el pool
        from sqlalchemy import or_
        db_session = g.get('db_session_chat')
        if not db_session:
            from infraestructura.base_datos.base import obtener_gestor
            gestor = obtener_gestor()
            db_session = gestor.session()
            g.db_session_chat = db_session

        try:
            # Buscar usuarios que coincidan con el query
            from infraestructura.persistencia.modelos.modelo_usuario import ModeloUsuario

            usuarios = db_session.query(ModeloUsuario).filter(
                or_(
                    ModeloUsuario.full_name.ilike(f'%{query}%'),
                    ModeloUsuario.username.ilike(f'%{query}%'),
                    ModeloUsuario.email.ilike(f'%{query}%')
                ),
                ModeloUsuario.active == True
            ).limit(limite).all()

            # Excluir al usuario actual y normalizar nombres para usuarios institucionales
            usuario_actual = obtener_usuario_id()
            # 12/11/2026: cuentas que no deben ofrecerse para chatear ni llamar (p. ej. la de administración,
            # que lleva el mismo nombre que su dueño y confundía al elegir). CHAT_USUARIOS_OCULTOS=1,2 en .env
            import os as _os
            ocultos = {int(x) for x in _os.getenv('CHAT_USUARIOS_OCULTOS', '1').split(',') if x.strip().isdigit()}
            usuarios_lista = []
            for u in usuarios:
                if u.id != usuario_actual and u.id not in ocultos:
                    # 2026-06-12: los master tambien aparecen con su nombre real
                    usuarios_lista.append({
                        'id': u.id,
                        'name': u.full_name or u.username or u.email,
                        'email': u.email,
                        # La foto se guarda como nombre suelto: sin la ruta completa se pedía /chat/<archivo> (404)
                        'photo': obtener_foto_usuario_con_fallback(u.profile_picture, None),
                        'department': None,
                        'username': u.username,
                        'is_institutional': False
                    })

            # Aislamiento por dominio (multi-empresa): solo gente del mismo tenant
            try:
                import tenant_chat as _tc
                _perm = _tc.dominios_permitidos(_tc.emails_por_ids(db_session, [usuario_actual]).get(usuario_actual))
                if _perm is not None:
                    usuarios_lista = [u for u in usuarios_lista if _tc.dominio(u.get('email')) in _perm]
            except Exception:
                pass

            return jsonify({
                'success': True,
                'exito': True,
                'users': usuarios_lista,
                'usuarios': usuarios_lista
            }), 200

        finally:
            # No cerrar aquí - se cierra en teardown_request
            pass

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'exito': False,
            'error': 'Error interno del servidor',
            'mensaje': 'Error interno del servidor'
        }), 500


@bp_chat.route('/companeros', methods=['GET'])
@requiere_autenticacion
def listar_companeros():
    """Compañeros activos para escribirles (03/12, pedido de dirección): primero los de MI sede, luego
    el resto por sede y nombre. ?q= busca sin tildes y por palabras sueltas. ?limit= (máx. 500)."""
    import os as _os, unicodedata
    from sqlalchemy import text
    try:
        db = g.get('db_session_chat')
        if not db:
            from infraestructura.base_datos.base import obtener_gestor
            db = obtener_gestor().session()
            g.db_session_chat = db
        yo = obtener_usuario_id()
        ocultos = [int(x) for x in _os.getenv('CHAT_USUARIOS_OCULTOS', '1').split(',') if x.strip().isdigit()] or [0]
        q = ''.join(c for c in unicodedata.normalize('NFD', request.args.get('q', '').lower())
                    if unicodedata.category(c) != 'Mn')
        palabras = [f'%{p}%' for p in q.split()][:5] or ['%']
        limite = max(1, min(request.args.get('limit', 300, type=int), 500))
        filas = db.execute(text("""
            WITH mia AS (SELECT t.sucursal_id FROM usuarios u JOIN trabajadores t ON t.id = u.trabajador_id WHERE u.id = :yo)
            SELECT u.id,
                   COALESCE(NULLIF(TRIM(nm.nombre), ''), NULLIF(TRIM(u.full_name), ''), u.username) AS nombre,
                   u.email, u.profile_picture, s.nombre AS sede, d.nombre AS departamento,
                   COALESCE(t.sucursal_id = (SELECT sucursal_id FROM mia), FALSE) AS misma_sede
            FROM usuarios u
            LEFT JOIN trabajadores t ON t.id = u.trabajador_id
            LEFT JOIN sucursales s ON s.id = t.sucursal_id
            LEFT JOIN departamentos_empresa d ON d.id = t.departamento_id
            LEFT JOIN chat_nombre_mostrar nm ON nm.usuario_id = u.id
            WHERE u.active AND u.id <> :yo AND NOT (u.id = ANY(:ocultos))
              AND (t.id IS NULL OR UPPER(TRIM(t.estado)) = 'ACTIVO')
              AND unaccent(lower(concat_ws(' ', u.full_name, u.username, u.email, nm.nombre))) LIKE ALL (:pal)
            ORDER BY misma_sede DESC, sede NULLS LAST, nombre
            LIMIT :lim"""), {'yo': yo, 'ocultos': ocultos, 'pal': palabras, 'lim': limite}).mappings().all()
        lista = [{'id': f['id'], 'name': f['nombre'], 'email': f['email'],
                  'photo': obtener_foto_usuario_con_fallback(f['profile_picture'], None),
                  'sede': f['sede'], 'department': f['departamento'], 'misma_sede': bool(f['misma_sede'])}
                 for f in filas]
        try:   # mismo aislamiento por dominio que /users/search
            import tenant_chat as _tc
            _perm = _tc.dominios_permitidos(_tc.emails_por_ids(db, [yo]).get(yo))
            if _perm is not None:
                lista = [u for u in lista if _tc.dominio(u.get('email')) in _perm]
        except Exception:
            pass
        return jsonify({'success': True, 'exito': True, 'users': lista, 'usuarios': lista}), 200
    except Exception:
        import traceback
        traceback.print_exc()
        try:
            g.get('db_session_chat') and g.db_session_chat.rollback()
        except Exception:
            pass
        return jsonify({'success': False, 'exito': False, 'error': 'Error interno del servidor'}), 500


@bp_chat.route('/trabajadores/activos', methods=['GET'])
@requiere_autenticacion
def obtener_trabajadores_activos():
    """
    Obtiene la lista de trabajadores activos para iniciar chat.

    Query params:
        limit: int (default 30)
        q: string (filtro de búsqueda opcional)

    Response:
        {
            "success": true,
            "trabajadores": [...]
        }
    """
    try:
        limite = request.args.get('limit', 30, type=int)
        query = request.args.get('q', '').strip()
        usuario_actual = obtener_usuario_id()

        from config_nomina import NominaDBConfig
        from sqlalchemy import create_engine, text

        from interfaces.api.directorio_nomina import armar_lista, candidatos

        engine = create_engine(NominaDBConfig.NOMINA_DATABASE_URI)

        # Se piden más filas de las que se van a devolver: parte de la gente de nómina no
        # tiene cuenta de usuario y se cae por el camino al traducir el correo.
        holgura = min(max(limite * 4, limite + 20), 300)

        with engine.connect() as conn:
            # `estado` se compara normalizado: nómina guarda «Activo», hubo épocas con
            # «ACTIVO» y con espacios de más, y comparar literal dejaba la lista vacía.
            sql = """
                SELECT
                    t.id,
                    t.nombres || ' ' || t.apellidos as nombre_completo,
                    t.foto_perfil,
                    t.email_institucional,
                    t.estado,
                    c.nombre as cargo,
                    d.nombre as departamento
                FROM trabajadores t
                LEFT JOIN cargos c ON t.cargo_id = c.id
                LEFT JOIN departamentos_empresa d ON t.departamento_id = d.id
                WHERE UPPER(TRIM(t.estado)) = 'ACTIVO'
                AND COALESCE(TRIM(t.email_institucional), '') <> ''
            """

            if query:
                sql += """ AND (
                    LOWER(t.nombres || ' ' || t.apellidos) LIKE LOWER(:query)
                    OR LOWER(t.email_institucional) LIKE LOWER(:query)
                )"""

            sql += " ORDER BY t.nombres, t.apellidos LIMIT :limit"

            params = {'limit': holgura}
            if query:
                params['query'] = f'%{query}%'

            filas = []
            for row in conn.execute(text(sql), params).mappings():
                # Construir URL de foto correctamente
                foto_url = None
                if row['foto_perfil']:
                    foto = row['foto_perfil']
                    if foto.startswith(('http://', 'https://')):
                        foto_url = foto
                    elif foto.startswith('/'):
                        foto_url = foto
                    elif foto.startswith('uploads/'):
                        foto_url = f'/static/{foto}'
                    else:
                        # Asumir que es solo el nombre del archivo
                        foto_url = f'/static/uploads/nomina/fotos/{foto}'
                filas.append({
                    'id': row['id'],
                    'nombre_completo': row['nombre_completo'],
                    'email_institucional': row['email_institucional'],
                    'estado': row['estado'],
                    'cargo': row['cargo'],
                    'departamento': row['departamento'],
                    'foto_url': foto_url,
                })

        # Del correo de nómina a la CUENTA del chat, en una sola consulta.
        # Sin esto se devolvía el id de nómina como si fuera el del chat, y no coinciden:
        # habría abierto la conversación de otra persona.
        cuentas = {}
        correos = candidatos(filas)
        if correos:
            db_session = g.get('db_session_chat')
            if not db_session:
                from infraestructura.base_datos.base import obtener_gestor
                db_session = obtener_gestor().session()
                g.db_session_chat = db_session
            from infraestructura.persistencia.modelos.modelo_usuario import ModeloUsuario
            for u in (db_session.query(ModeloUsuario)
                      .filter(ModeloUsuario.active == True)  # noqa: E712 (SQLAlchemy)
                      .filter(ModeloUsuario.email.in_(correos))
                      .all()):
                cuentas[(u.email or '').strip().lower()] = {
                    'id': u.id,
                    'nombre': (u.full_name or u.username or u.email or '').strip(),
                }

        trabajadores = armar_lista(filas, cuentas, usuario_actual, limite)

        # Nombre para mostrar: encontrar también por ese nombre y superponerlo en los resultados.
        try:
            from interfaces.api import nombre_mostrar as _nm
            db_session = g.get('db_session_chat')
            if not db_session:
                from infraestructura.base_datos.base import obtener_gestor as _og
                db_session = _og().session(); g.db_session_chat = db_session
            _ya = {t.get('id') for t in trabajadores}
            if query:
                from sqlalchemy import text as _tq
                _extra_ids = [i for i in _nm.ids_por_nombre(db_session, query, limite)
                              if i not in _ya and i != usuario_actual]
                if _extra_ids:
                    _fe = db_session.execute(_tq(
                        "SELECT id, COALESCE(NULLIF(TRIM(full_name),''), username, email), email "
                        "FROM usuarios WHERE id = ANY(:ids) AND active = TRUE"), {'ids': _extra_ids}).fetchall()
                    for r in _fe:
                        trabajadores.append({'id': r[0], 'nombre': r[1], 'nombre_completo': r[1],
                                             'name': r[1], 'email_institucional': r[2], 'foto_url': None})
            _dn = _nm.resolver(db_session, [t.get('id') for t in trabajadores if t.get('id')])
            for t in trabajadores:
                v = _dn.get(t.get('id'))
                if v:
                    for k in ('nombre', 'nombre_completo', 'name'):
                        if k in t:
                            t.setdefault('nombre_oficial', t.get(k))
                            t[k] = v
                    t['nombre_mostrar'] = v
        except Exception:
            pass

        # Presencia, ya con los id de cuenta
        if trabajadores:
            servicio = obtener_servicio_chat()
            presencias = servicio.obtener_presencia([t['id'] for t in trabajadores])
            for trab in trabajadores:
                trab['online'] = presencias.get(trab['id'], {'online': False}).get('online', False)

        return jsonify({
            'success': True,
            'exito': True,
            'trabajadores': trabajadores,
            'users': trabajadores  # Alias para compatibilidad
        }), 200

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'exito': False,
            'error': 'Error interno del servidor'
        }), 500


@bp_chat.route('/unread/count', methods=['GET'])
@requiere_autenticacion
def obtener_no_leidos_total():
    """
    Obtiene el total de mensajes no leidos.

    Response:
        {
            "exito": true,
            "count": int
        }
    """
    try:
        servicio = obtener_servicio_chat()
        # Sumar no leidos de todas las conversaciones
        conversaciones = servicio.obtener_conversaciones(
            obtener_usuario_id(), limite=100
        )
        total = sum(c.mensajes_no_leidos for c in conversaciones)

        return jsonify({
            'exito': True,
            'count': total
        }), 200

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            'exito': False,
            'mensaje': 'Error interno del servidor'
        }), 500


@bp_chat.route('/no-leidos', methods=['GET'])
@requiere_autenticacion
def obtener_no_leidos_app():
    """T-42: total de mensajes sin leer para el globito del cliente Windows.

    Response: {"total": N}. Ante cualquier error responde 0: un contador nunca
    debe romper la app.
    """
    try:
        servicio = obtener_servicio_chat()
        conversaciones = servicio.obtener_conversaciones(obtener_usuario_id(), limite=100)
        return jsonify({'total': sum(c.mensajes_no_leidos for c in conversaciones)}), 200
    except Exception:
        import traceback
        traceback.print_exc()
        return jsonify({'total': 0}), 200
