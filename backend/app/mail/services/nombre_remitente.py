"""Nombre con el que sale el correo («Nombre <correo>»).

06/11/2026: antes solo se usaba user_preferences.display_name y 11 de 20 personas no lo tenían
configurado: su correo salía solo con la dirección. Ahora, si la persona no puso un nombre en sus
preferencias, se usa el del buzón (mailbox.name, el mismo que tenía en Zimbra).
"""


async def nombre_para_envio(db, username: str) -> str:
    row = await db.fetchrow(
        """
        SELECT COALESCE(TRIM(p.display_name), '') AS preferido,
               COALESCE(TRIM(up.display_name), '') AS nomina,
               COALESCE(up.fuente, '') AS fuente_nomina,
               COALESCE(TRIM(m.name), '') AS buzon,
               COALESCE(m.local_part, '') AS local_part
        FROM (SELECT $1::text AS u) x
        LEFT JOIN user_preferences p ON p.username = x.u
        LEFT JOIN mailbox m ON m.username = x.u
        LEFT JOIN user_profiles up ON lower(up.user_email) = lower(x.u)
        """,
        username,
    )
    if not row:
        return ""
    if row["preferido"]:
        return row["preferido"]
    # Sin preferencia propia: la persona que hoy ocupa el cargo, según la nómina (04/12/2026).
    if row["nomina"] and row["fuente_nomina"] in ("nomina", "nomina-nombre"):
        return row["nomina"]
    buzon = " ".join((row["buzon"] or "").split())
    # «info», «webmaster»…: el nombre del buzón es solo el usuario; no aporta nada.
    if buzon and buzon.lower() not in (row["local_part"].lower(), username.lower()):
        return buzon
    # Último recurso: nombre legible del cargo (user_profiles), NUNCA el usuario crudo.
    if row["nomina"]:
        return row["nomina"]
    return ""
