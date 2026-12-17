-- Evidencia al completar las tareas con seguimiento (17/12/2026).
-- Solo agrega una columna y una tabla: no borra ni cambia nada de lo que hay. Idempotente.
-- Se aplica como el usuario de la aplicación (el de DATABASE_URL). El arranque del backend aplica lo mismo
-- (app/tareas/evidencia.py, DDL).
-- pide_evidencia: quien asigna pide que, al completarla, se entregue evidencia.
-- task_evidencias: archivo pequeño o copia .eml de un correo (en task_adjuntos) o enlace del Drive Maquita.

ALTER TABLE task_cards ADD COLUMN IF NOT EXISTS pide_evidencia BOOLEAN NOT NULL DEFAULT FALSE;
CREATE TABLE IF NOT EXISTS task_evidencias (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    card_id     UUID NOT NULL REFERENCES task_cards(id) ON DELETE CASCADE,
    tipo        TEXT NOT NULL,
    adjunto_id  UUID REFERENCES task_adjuntos(id) ON DELETE CASCADE,
    url         TEXT,
    titulo      TEXT NOT NULL DEFAULT '',
    correo      JSONB,
    nota        TEXT NOT NULL DEFAULT '',
    subido_por  TEXT NOT NULL,
    creado_en   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_task_evidencias_card ON task_evidencias(card_id);
