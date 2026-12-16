# -*- coding: utf-8 -*-
"""Extras del listado de conversaciones (13/11/2026).

Añade, en UNA sola consulta por lote, indicadores que la lista no traía:
- `notas`: True si la conversación es «Mis notas» (grupo con description='notas-personales').
- `silenciado` / `silenciado_hasta`: silencio de la persona (chat_participants.is_muted/muted_until),
  tratando como NO silenciado un `muted_until` ya vencido.

Lo llama chat_conversaciones.py tras armar `conv_list`. Se mantiene aparte para no engordar ese módulo
y para ser el punto único donde se enriquece el listado (aquí se podrá sumar el nombre para mostrar).
"""
from datetime import datetime, timezone

NOTAS_DESC = 'notas-personales'


def _vigente(hasta, ahora):
    if hasta is None:
        return True  # silencio permanente
    try:
        if hasta.tzinfo is None:
            hasta = hasta.replace(tzinfo=timezone.utc)
        return hasta > ahora
    except Exception:
        return True


def enriquecer(db_session, usuario_id, conv_list):
    ids = [c.get('id') for c in conv_list if c.get('id')]
    if not ids or db_session is None:
        return
    from sqlalchemy import text
    desc = {}
    try:
        filas = db_session.execute(text(
            "SELECT id, description FROM chat_conversations WHERE id = ANY(:ids)"
        ), {'ids': ids}).fetchall()
        desc = {f[0]: (f[1] or '') for f in filas}
    except Exception:
        desc = {}
    smap = {}
    try:
        ahora = datetime.now(timezone.utc)
        sil = db_session.execute(text(
            "SELECT conversation_id, is_muted, muted_until FROM chat_participants "
            "WHERE user_id = :u AND conversation_id = ANY(:ids)"
        ), {'u': usuario_id, 'ids': ids}).fetchall()
        for cid, muted, hasta in sil:
            activo = bool(muted) and _vigente(hasta, ahora)
            smap[cid] = (activo, hasta if activo else None)
    except Exception:
        smap = {}
    for c in conv_list:
        cid = c.get('id')
        c['notas'] = (desc.get(cid, '') == NOTAS_DESC)
        activo, hasta = smap.get(cid, (False, None))
        c['silenciado'] = activo
        c['silenciado_hasta'] = hasta.isoformat() if hasta else None

    # Nombre para mostrar del OTRO de cada conversación directa (se superpone al nombre, sin perder el
    # oficial: queda en `nombre_oficial`). Así en el listado se ve como la persona eligió aparecer.
    try:
        from interfaces.api import nombre_mostrar as _nm
        otros = {}
        for c in conv_list:
            ou = c.get('other_user') or {}
            oid = ou.get('id') or c.get('otro_usuario', {}).get('id')
            if oid:
                otros[oid] = c
        nombres = _nm.resolver(db_session, list(otros.keys())) if otros else {}
        for oid, c in otros.items():
            dn = nombres.get(oid)
            if not dn:
                continue
            oficial = c.get('nombre')
            c['nombre_oficial'] = oficial
            c['nombre'] = dn
            c['display_name'] = dn
            c['name'] = dn
            for clave in ('other_user', 'otro_usuario'):
                if isinstance(c.get(clave), dict):
                    c[clave]['nombre_oficial'] = c[clave].get('nombre') or c[clave].get('name')
                    c[clave]['nombre'] = dn
                    c[clave]['name'] = dn
                    c[clave]['nombre_mostrar'] = dn
            c['nombre_mostrar'] = dn
    except Exception:
        pass
