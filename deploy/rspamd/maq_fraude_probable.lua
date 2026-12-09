-- ===== Marca «[FRAUDE PROBABLE]» en el asunto (09/12/2026) =====
-- Motivo: el 09/12/2026 una «factura electrónica» falsa (23,49 puntos) llegó a No deseado de
-- un buzón de la casa y se veía igual que un boletín de 6 puntos (rewrite_subject = null
-- desde el 06/11). Autorizado por Wilson (09/12/2026): marcar el asunto solo en lo claramente fraudulento.
-- Lo lee el webmail: frontend/src/components/mail/AvisoFraude.tsx muestra un aviso rojo con esta marca.
--
-- Regla: puntaje total MENOS los símbolos de publicidad (Mailchimp y listas de publicidad suman
-- 10-22 puntos y no son fraude) >= UMBRAL  ->  asunto «[FRAUDE PROBABLE] …», X-Maquita-Fraude: probable,
-- X-Spam-Flag: YES (after.sieve lo manda a No deseado). No cambia la acción ni rechaza nada.
-- No se aplica a: correo autenticado o de la red interna, ni a lo que ya marcó la regla de Teams
-- («[FRAUDE ALTO - NO RESPONDER]»).
-- Vuelta atrás: borrar este archivo y «systemctl reload rspamd».

local rspamd_logger = require "rspamd_logger"
local rspamd_util = require "rspamd_util"
local rspamd_ip = require "rspamd_ip"
local lua_mime = require "lua_mime"

local UMBRAL = 15.0
local MARCA = '[FRAUDE PROBABLE]'

-- Símbolos de publicidad: se descuentan del puntaje (son spam comercial, no fraude).
local SIMBOLOS_PUBLICIDAD = {
  'MAQ_PUBLICIDAD_PLATAFORMA',
  'MAQ_SPAM_REMITENTE_VISIBLE',
  'MAQ_BOLETIN_SPAM',
}

-- Redes propias: lo que sale de aquí no se marca. Las privadas van fijas; las públicas de la casa,
-- en un mapa del servidor (una red por línea, p. ej. 192.0.2.0/24), fuera del repositorio.
local REDES_PRIVADAS = {
  { rspamd_ip.from_string('10.0.0.0'), 8 },
  { rspamd_ip.from_string('172.16.0.0'), 12 },
  { rspamd_ip.from_string('192.168.0.0'), 16 },
}
local redes_propias = rspamd_config:add_map({
  url = '/etc/rspamd/local.d/maps/redes_internas.map',
  type = 'radix',
  description = 'Redes propias: su correo no recibe la marca [FRAUDE PROBABLE]',
})

local function es_interna(ip)
  if not (ip and ip:is_valid()) then return true end
  if ip:is_local() then return true end
  if redes_propias and redes_propias:get_key(ip) then return true end
  if ip:get_version() ~= 4 then return false end
  for _, red in ipairs(REDES_PRIVADAS) do
    if ip:apply_mask(red[2]) == red[1]:apply_mask(red[2]) then return true end
  end
  return false
end

-- Asunto codificado según RFC 2047 (igual que maq_teams_fraude.lua).
local function asunto_codificado(texto)
  local trozos, actual = {}, ''
  for ch in texto:gmatch('[%z\1-\127\194-\244][\128-\191]*') do
    if #actual + #ch > 45 then trozos[#trozos + 1] = actual; actual = '' end
    actual = actual .. ch
  end
  if actual ~= '' then trozos[#trozos + 1] = actual end
  for i, t in ipairs(trozos) do trozos[i] = '=?UTF-8?B?' .. tostring(rspamd_util.encode_base64(t)) .. '?=' end
  return table.concat(trozos, '\r\n ')
end

local function maq_fraude_probable(task)
  if task:get_user() then return end
  if es_interna(task:get_from_ip()) then return end
  if task:has_symbol('MAQ_TEAMS_FRAUDE') then return end

  local total = (task:get_metric_score('default') or {})[1] or 0
  local publicidad = 0
  for _, s in ipairs(SIMBOLOS_PUBLICIDAD) do
    local r = task:get_symbol(s)
    if r and r[1] and r[1].score and r[1].score > 0 then publicidad = publicidad + r[1].score end
  end
  local puntaje = total - publicidad
  if puntaje < UMBRAL then return end

  local asunto = task:get_subject() or ''
  if asunto:find('[FRAUDE', 1, true) then return end

  task:insert_result('MAQ_FRAUDE_PROBABLE', 1.0, string.format('%.1f', puntaje))
  lua_mime.modify_headers(task, {
    remove = { ['Subject'] = 0 },
    add = {
      ['Subject'] = { value = asunto_codificado(MARCA .. ' ' .. asunto), order = 0 },
      ['X-Maquita-Fraude'] = { value = 'probable', order = 0 },
      ['X-Spam-Flag'] = { value = 'YES', order = 0 },
    },
  })
  rspamd_logger.infox(task, 'MAQ_FRAUDE_PROBABLE: rcpt=%s puntaje=%s (total %s, publicidad %s) asunto=%s',
    task:get_principal_recipient(), puntaje, total, publicidad, asunto)
end

rspamd_config:register_symbol({
  name = 'MAQ_FRAUDE_PROBABLE',
  type = 'postfilter',
  callback = maq_fraude_probable,
  priority = 1,
  score = 0.0,
  group = 'maquita_fraude',
  description = 'Puntaje sin publicidad >= 15: asunto marcado [FRAUDE PROBABLE]',
})
