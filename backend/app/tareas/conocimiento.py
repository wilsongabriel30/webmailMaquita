"""«En conocimiento» de una tarea asignada (16/12/2026).

Personas que hacen el seguimiento sin ser responsables: por ejemplo, quien lleva el seguimiento de las tareas
que asigna una jefatura. Ven la tarea (con sus subtareas, comentarios y archivos), la tienen en «Asignadas por
mí», pueden comentar y reciben el aviso al crearse y si vence. No la completan, no cambian su estado ni la editan:
eso sigue siendo de quien la recibió y de quien la asignó.
"""

from __future__ import annotations

from app.tareas import avisos

DDL = """
CREATE TABLE IF NOT EXISTS task_conocimiento (
    card_id      UUID NOT NULL REFERENCES task_cards(id) ON DELETE CASCADE,
    email        TEXT NOT NULL,
    agregado_por TEXT NOT NULL,
    agregado_en  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (card_id, email)
);
CREATE INDEX IF NOT EXISTS task_conocimiento_email ON task_conocimiento (email);
"""

# Columna para el SELECT de tareas (alias de la tarea: c).
COLUMNA = (
    "COALESCE((SELECT array_agg(k.email ORDER BY k.agregado_en) FROM task_conocimiento k "
    "WHERE k.card_id = c.id), '{}') AS conocimiento"
)
# Condición «$1 está en conocimiento de la tarea c».
ES_DE = (
    "EXISTS (SELECT 1 FROM task_conocimiento k WHERE k.card_id = c.id AND k.email = $1)"
)


def de_fila(row) -> list[str]:
    return list(row["conocimiento"] or []) if "conocimiento" in row.keys() else []


def limpiar(correos, excluir) -> list[str]:
    fuera = {(e or "").lower() for e in excluir}
    vistos: list[str] = []
    for c in correos or []:
        c = (c or "").strip().lower()
        if "@" in c and c not in fuera and c not in vistos:
            vistos.append(c)
    return vistos


async def guardar(db, card_id, correos, por: str, excluir) -> list[str]:
    """Deja exactamente esas personas en conocimiento. Devuelve las que se agregaron (para avisarles)."""
    nuevos_set = limpiar(correos, excluir)
    antes = {
        r["email"]
        for r in await db.fetch(
            "SELECT email FROM task_conocimiento WHERE card_id = $1", card_id
        )
    }
    await db.execute(
        "DELETE FROM task_conocimiento WHERE card_id = $1 AND NOT (email = ANY($2::text[]))",
        card_id,
        nuevos_set,
    )
    agregados = [c for c in nuevos_set if c not in antes]
    for c in agregados:
        await db.execute(
            "INSERT INTO task_conocimiento (card_id, email, agregado_por) VALUES ($1, $2, $3) ON CONFLICT DO NOTHING",
            card_id,
            c,
            por,
        )
    return agregados


async def de_tarea(db, card_id) -> list[str]:
    return [
        r["email"]
        for r in await db.fetch(
            "SELECT email FROM task_conocimiento WHERE card_id = $1 ORDER BY agregado_en",
            card_id,
        )
    ]


async def avisar(db, user: str, tarea, correos) -> None:
    """Aviso (app, correo y campanita) a quienes se pusieron en conocimiento."""
    if not correos:
        return
    responsables = ", ".join(
        avisos.nombre(a) for a in (tarea.asignados or [])
    ) or avisos.nombre(user)
    await avisos.emitir(
        correos,
        f"En conocimiento: tarea de {avisos.nombre(user)}",
        f"{tarea.titulo} — responsable: {responsables}",
        avisos.url_tarea(tarea.id),
        user,
        {"tarea_id": str(tarea.id), "accion": "conocimiento"},
        db,
        tarea.id,
        "conocimiento",
    )
