#!/opt/maquita-webmail/backend/venv/bin/python3
"""Nombre del buzón de CARGO según la persona de la nómina (04/12/2026).

El remitente (From), la firma, Teams y el directorio leen `user_preferences.display_name`.
En los buzones por cargo ese campo tenía el nombre de usuario pegado
(el usuario, no la persona). Aquí se copia, desde UNA sola fuente (la nómina de Raíces, ya volcada a
`user_profiles` por jefes.py), el nombre de la persona que HOY ocupa el cargo; si no hay persona
asignada, el nombre legible del cargo. NUNCA el usuario crudo.

`user_preferences.display_name_fuente` guarda quién puso el nombre:
  'nomina'  -> persona del cargo (nómina). Se mantiene solo.
  'cargo'   -> nombre legible del cargo (sin persona asignada).
  'manual'  -> lo fijó Tecnología a mano; tiene PRIORIDAD y NO se pisa.

No reescribe el historial: solo cambia el nombre actual/futuro (los correos y eventos ya enviados
conservan el nombre con que salieron). Lo ejecuta el cron `maquita-tareas` (ver /etc/cron.d).
"""

import asyncio
import os
import sys

sys.path.insert(0, "/opt/maquita-webmail/backend")
os.chdir("/opt/maquita-webmail/backend")

import asyncpg  # noqa: E402

SYNC_SQL = """
UPDATE user_preferences up
   SET display_name = r.nombre,
       display_name_fuente = r.fuente,
       updated_at = now()
  FROM (
    SELECT lower(m.username) AS username,
           COALESCE(NULLIF(trim(pr.display_name), ''),
                    initcap(replace(split_part(m.username, '@', 1), '.', ' '))) AS nombre,
           CASE WHEN COALESCE(pr.fuente, '') IN ('nomina', 'nomina-nombre')
                     AND NULLIF(trim(pr.display_name), '') IS NOT NULL
                THEN 'nomina' ELSE 'cargo' END AS fuente
      FROM mailbox m
      LEFT JOIN user_profiles pr ON lower(pr.user_email) = lower(m.username)
     WHERE m.active
  ) r
 WHERE lower(up.username) = r.username
   AND up.display_name_fuente IS DISTINCT FROM 'manual'
   AND (COALESCE(trim(up.display_name), '') <> COALESCE(trim(r.nombre), '')
        OR up.display_name_fuente IS DISTINCT FROM r.fuente)
"""


async def sincronizar(db) -> int:
    """Copia a user_preferences.display_name el nombre de la nómina/cargo (sin tocar lo manual)."""
    res = await db.execute(SYNC_SQL)
    try:
        return int(res.split()[-1])
    except (ValueError, IndexError):
        return 0


def _dsn() -> str:
    for linea in open(".env", encoding="utf-8"):
        if linea.startswith("DATABASE_URL="):
            dsn = linea.split("=", 1)[1].strip()
            return dsn.replace("postgresql+asyncpg://", "postgresql://").replace(
                "+asyncpg", ""
            )
    raise SystemExit("Falta DATABASE_URL en .env")


async def _main() -> None:
    db = await asyncpg.connect(_dsn())
    try:
        n = await sincronizar(db)
        print("nombre_buzon: %d buzones actualizados desde la nómina/cargo" % n)
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(_main())
