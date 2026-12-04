import { useEffect, useState } from "react";
import { api } from "../api/client";
import { SectionHelp } from "../components/SectionHelp";
import { DrivePanel, type DriveConfig } from "../components/DrivePanel";
import { CuentasAsignadasBuzon } from "../components/CuentasAsignadasBuzon";
import { BotonDesbloqueo, useBloqueosAcceso } from "../components/BotonDesbloqueo";
import { ImportarCsv } from "./buzones/ImportarCsv";
import { DistintivoDosPasos, FiltroDosPasosBuzones, coincideDosPasos, filtroDosPasosInicial, useResumenDosPasos, type FiltroDosPasos } from "./buzones/DosPasos";

interface Mailbox { username: string; name: string; domain: string; quota: number; active: boolean; phone: string; email_other: string; created: string; dos_pasos?: boolean; dos_pasos_desde?: string | null; dos_pasos_obligatoria?: boolean }

export function Mailboxes() {
  const [mailboxes, setMailboxes] = useState<Mailbox[]>([]);
  const [quotas, setQuotas] = useState<Record<string, any>>({});
  const [filter, setFilter] = useState("");
  const [filtroDosPasos, setFiltroDosPasos] = useState<FiltroDosPasos>(filtroDosPasosInicial);   // el tablero enlaza con ?dos_pasos=sin
  const dosPasos = useResumenDosPasos();
  const [showForm, setShowForm] = useState(false);
  const [importar, setImportar] = useState(false);
  const [form, setForm] = useState({ username: "", password: "", password2: "", name: "", quota_mb: 0 });
  const [verPw, setVerPw] = useState(false);  // ojo para ver la contraseña escrita (09/11/2026)
  // La dirección se compone: parte local + dominio del servidor (elegido de la lista, con búsqueda)
  const [dominios, setDominios] = useState<string[]>([]);
  const [localParte, setLocalParte] = useState("");
  const [dominio, setDominio] = useState("");
  useEffect(() => {
    api.get<{ domain: string; active?: boolean }[]>("/domains")
      .then((ds) => { const lista = ds.filter((d) => d.active !== false).map((d) => d.domain).sort(); setDominios(lista); if (lista.length === 1) setDominio(lista[0]); })
      .catch(() => setDominios([]));
  }, []);
  useEffect(() => {
    const local = localParte.trim().toLowerCase().replace(/\s+/g, "");
    setForm((f) => ({ ...f, username: local && dominio ? `${local}@${dominio}` : "" }));
  }, [localParte, dominio]);
  // Drive (Almacén): cuota y vínculo con una persona del directorio (modo nómina)
  const [driveCfg, setDriveCfg] = useState<DriveConfig | null>(null);
  const [driveGb, setDriveGb] = useState<string>("");
  const [drivePersona, setDrivePersona] = useState<{ id: number; full_name: string; email: string } | null>(null);
  const [driveAviso, setDriveAviso] = useState("");
  const [driveUser, setDriveUser] = useState<string | null>(null);
  useEffect(() => { api.get<DriveConfig>("/drive/config").then((c) => { setDriveCfg(c); setDriveGb(String(c.cuota_defecto_gb)); }).catch(() => setDriveCfg(null)); }, []);
  const [editPw, setEditPw] = useState<string | null>(null);
  const [newPw, setNewPw] = useState("");
  const [newPw2, setNewPw2] = useState("");

  // Editar datos del buzón (nombre, cuota, teléfono, correo alterno)
  const [editBox, setEditBox] = useState<Mailbox | null>(null);
  const [editBoxForm, setEditBoxForm] = useState({ name: "", quota_mb: 0, phone: "", email_other: "" });
  const [editBoxError, setEditBoxError] = useState("");
  const [nombreRem, setNombreRem] = useState<{ display_name: string; fuente: string }>({ display_name: "", fuente: "" });
  const [nombreRemEdit, setNombreRemEdit] = useState("");
  const openEditBox = (m: Mailbox) => {
    setEditBox(m);
    setEditBoxForm({ name: m.name || "", quota_mb: Math.round((m.quota || 0) / 1048576), phone: m.phone || "", email_other: m.email_other || "" });
    setEditBoxError("");
    setNombreRem({ display_name: "", fuente: "" }); setNombreRemEdit("");
    api.get<any>(`/mailboxes/${encodeURIComponent(m.username)}/detail`).then((d) => { setNombreRem({ display_name: d.display_name || "", fuente: d.display_name_fuente || "" }); setNombreRemEdit(d.display_name || ""); }).catch(() => {});
  };
  const saveEditBox = async () => {
    if (!editBox) return;
    if (editBoxForm.quota_mb < 0) { setEditBoxError("La cuota no puede ser negativa"); return; }
    if (!confirm(`Guardar cambios de ${editBox.username}? Cuota: ${editBoxForm.quota_mb > 0 ? editBoxForm.quota_mb + " MB" : "sin límite"}. Se registra en auditoria.`)) return;
    try {
      await api.put(`/mailboxes/${encodeURIComponent(editBox.username)}`, {
        name: editBoxForm.name,
        quota: editBoxForm.quota_mb * 1048576,
        phone: editBoxForm.phone,
        email_other: editBoxForm.email_other,
      });
      setEditBox(null); load();
    } catch (e: any) {
      setEditBoxError(e.message || "Error al guardar");
    }
  };
  const refrescarNombreRem = async (u: string) => {
    try { const d = await api.get<any>(`/mailboxes/${encodeURIComponent(u)}/detail`); setNombreRem({ display_name: d.display_name || "", fuente: d.display_name_fuente || "" }); setNombreRemEdit(d.display_name || ""); } catch { /* */ }
  };
  const guardarNombreRem = async () => {
    if (!editBox) return;
    const nombre = nombreRemEdit.trim();
    if (!nombre) { setEditBoxError("El nombre del remitente es obligatorio"); return; }
    try { await api.put(`/mailboxes/${encodeURIComponent(editBox.username)}/nombre-remitente`, { name: nombre }); await refrescarNombreRem(editBox.username); }
    catch (e: any) { setEditBoxError(e.message || "Error al fijar el nombre"); }
  };
  const volverNomina = async () => {
    if (!editBox) return;
    try { await api.put(`/mailboxes/${encodeURIComponent(editBox.username)}/nombre-remitente`, { usar_nomina: true }); await refrescarNombreRem(editBox.username); }
    catch (e: any) { setEditBoxError(e.message || "Error"); }
  };

  // Grupos del usuario
  const [groupsUser, setGroupsUser] = useState<string | null>(null);
  const [userGroups, setUserGroups] = useState<any[]>([]);
  const [groupsLoading, setGroupsLoading] = useState(false);

  const loadUserGroups = async (username: string) => {
    if (groupsUser === username) { setGroupsUser(null); return; }
    setGroupsUser(username);
    setGroupsLoading(true);
    try {
      const data = await api.get<any[]>(`/groups/by-member?email=${encodeURIComponent(username)}`);
      setUserGroups(data);
    } catch { setUserGroups([]); }
    setGroupsLoading(false);
  };

  // Cambiar titular
  const [titularUser, setTitularUser] = useState<string | null>(null);
  const [titularForm, setTitularForm] = useState({ new_name: "", new_password: "", new_password2: "", new_cargo: "", new_phone: "", send_notification: true, notification_message: "" });
  const [titularLoading, setTitularLoading] = useState(false);
  const [titularResult, setTitularResult] = useState<any>(null);

  const load = () => { api.get<Mailbox[]>("/mailboxes").then(setMailboxes); api.get<Record<string, any>>("/mailboxes/quota/all").then(setQuotas).catch(() => {}); dosPasos.recargar(); };
  useEffect(() => { load(); }, []);
  const bloqueos = useBloqueosAcceso();

  const [createError, setCreateError] = useState("");
  const create = async () => {
    setCreateError("");
    if (!localParte.trim()) { setCreateError("Escribe el nombre de la cuenta (lo que va antes de la arroba)"); return; }
    if (!dominio || !dominios.includes(dominio)) { setCreateError("Elige un dominio de la lista: solo se pueden crear buzones en dominios de este servidor"); return; }
    if (!/^[a-z0-9._+-]+$/.test(localParte.trim().toLowerCase())) { setCreateError("El nombre de la cuenta solo admite letras, números, punto, guion, guion bajo y más"); return; }
    if (!form.username || !form.username.includes("@")) { setCreateError("Ingrese una dirección valida: usuario@dominio.com"); return; }
    if (!form.name.trim()) { setCreateError("El nombre completo es obligatorio"); return; }
    if (form.password.length < 6) { setCreateError("La contraseña debe tener mínimo 6 caracteres"); return; }
    if (form.password !== form.password2) { setCreateError("Las contraseñas no coinciden"); return; }
    try {
      await api.post("/mailboxes", { username: form.username, password: form.password, name: form.name, quota: form.quota_mb * 1048576 });
      // Drive: primero el vínculo (modo nómina), después la cuota. Si el Almacén no está, el buzón queda creado igual.
      if (driveCfg) {
        try {
          if (drivePersona) await api.post("/drive/enlace", { correo: form.username, usuario_id: drivePersona.id });
          const gb = parseFloat(driveGb || "0") || 0;
          if (gb !== driveCfg.cuota_defecto_gb || drivePersona) await api.post("/drive/cuota", { correo: form.username, cuota_gb: gb });
          setDriveAviso("");
        } catch (e: any) {
          setDriveAviso("Buzón creado; el Drive no quedó configurado: " + (e?.message || "error") + ". Usa el botón «Drive» del buzón.");
        }
      }
      setDrivePersona(null); setDriveGb(driveCfg ? String(driveCfg.cuota_defecto_gb) : "");
      setLocalParte(""); if (dominios.length !== 1) setDominio("");
      setShowForm(false); setForm({ username: "", password: "", password2: "", name: "", quota_mb: 0 }); load();
    } catch (e: any) {
      setCreateError(e.message || "Error al crear el buzón");
    }
  };
  const toggle = async (u: string) => { await api.post(`/mailboxes/${u}/toggle-active`); load(); };
  const del = async (u: string) => { if (confirm(`PRECAUCION EXTREMA: Se eliminara el buzón ${u} y TODOS sus correos permanentemente. Esta accion NO se puede deshacer. Continuar?`)) { await api.del(`/mailboxes/${u}`); load(); } };
  const changePw = async (u: string) => {
    if (newPw.length < 6) { alert("Mínimo 6 caracteres"); return; }
    if (newPw !== newPw2) { alert("Las contraseñas no coinciden. Escriba la misma contraseña en ambos campos."); return; }
    try {
      await api.put(`/mailboxes/${encodeURIComponent(u)}`, { password: newPw });
      setEditPw(null); setNewPw(""); setNewPw2(""); setVerPw(false); load(); alert("Contraseña actualizada correctamente para: " + u + ". La cuenta queda activa y desbloqueada.");
    } catch (e: any) {
      alert("Error al cambiar contraseña: " + (e?.detail || e?.message || "Error desconocido"));
    }
  };

  const impersonate = async (u: string) => {
    try {
      const res: any = await api.post(`/mailboxes/${u}/impersonate`);
      // Open webmail with impersonate token as query param
      // The webmail login page will detect the token and auto-authenticate
      const token = encodeURIComponent(res.token);
      const user = encodeURIComponent(u);
      const base = res.webmail_url || `${window.location.protocol}//${window.location.hostname}`;
      window.open(`${base}/webmail/?impersonate=${token}&user=${user}`, "_blank");
    } catch (e: any) {
      alert(e.message || "No se pudo abrir el buzón");
    }
  };

  const restablecer2fa = async (u: string) => {
    if (!confirm(`¿Restablecer el segundo factor de ${u}?\n\nÚselo cuando la persona perdió el teléfono y sus códigos de respaldo. Se borran su segundo factor, sus códigos y sus equipos de confianza, y se cierran sus sesiones. Entrará con su contraseña y lo configurará de nuevo. Se registra en auditoría.`)) return;
    try {
      const r: any = await api.post(`/segundo-factor/buzon/${encodeURIComponent(u)}/restablecer`);
      alert(r.tenia_segundo_factor ? `Segundo factor de ${u} restablecido. Sus sesiones se cerraron.` : `${u} no tenía segundo factor activo. Sus sesiones se cerraron.`);
      load();
    } catch (e: any) {
      alert("No se pudo restablecer: " + (e.message || "error desconocido"));
    }
  };

  const cambiarTitular = async () => {
    if (!titularUser) return;
    if (!titularForm.new_name.trim()) { alert("El nombre del nuevo titular es obligatorio"); return; }
    if (titularForm.new_password.length < 6) { alert("La contraseña debe tener mínimo 6 caracteres"); return; }
    if (titularForm.new_password !== titularForm.new_password2) { alert("Las contraseñas no coinciden"); return; }
    if (!confirm(
      `Va a cambiar el titular de ${titularUser}.\n\n` +
      `Esto hara:\n` +
      `- Cambiar el nombre visible a: ${titularForm.new_name}\n` +
      `- Cambiar la contraseña (el anterior titular perdera acceso)\n` +
      `- Actualizar la firma si tiene plantilla\n` +
      (titularForm.send_notification ? `- Enviar correo de notificación a contactos internos\n` : "") +
      `\nTodo queda registrado en auditoria. Continuar?`
    )) return;

    setTitularLoading(true);
    try {
      const res: any = await api.post(`/mailboxes/${titularUser}/cambiar-titular`, {
        new_name: titularForm.new_name,
        new_password: titularForm.new_password,
        new_cargo: titularForm.new_cargo,
        new_phone: titularForm.new_phone,
        send_notification: titularForm.send_notification,
        notification_message: titularForm.notification_message,
      });
      setTitularResult(res);
      load();
    } catch (e: any) {
      alert(`Error: ${e.message}`);
    }
    setTitularLoading(false);
  };

  const closeTitular = () => {
    setTitularUser(null);
    setTitularForm({ new_name: "", new_password: "", new_password2: "", new_cargo: "", new_phone: "", send_notification: true, notification_message: "" });
    setTitularResult(null);
  };

  const filtered = mailboxes.filter((m) => coincideDosPasos(filtroDosPasos, m.dos_pasos)).filter((m) => !filter || m.username.toLowerCase().includes(filter.toLowerCase()) || m.name?.toLowerCase().includes(filter.toLowerCase()));
  const formatQuota = (q: number) => q > 0 ? `${(q / 1048576).toFixed(0)} MB` : "Sin límite";

  return (
    <div className="p-6 space-y-5">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-ms-gray-130">Buzones ({mailboxes.length})</h1>
        <div className="flex items-center gap-2">
          <SectionHelp
            titulo="Buzones de correo"
            items={[
              { titulo: "Para qué sirve", desc: "Administra las cuentas de correo reales del servidor: crear, editar, bloquear, cambiar contraseñas y eliminar buzones. Cada fila es una cuenta que puede enviar y recibir correos." },
              { titulo: "Columnas Cuota y Uso", desc: "Cuota es el espacio máximo asignado (Sin límite si es 0). Uso muestra cuánto ocupa el buzón hoy; la barra se pone amarilla sobre 70% y roja sobre 90%." },
              { titulo: "Estado y Bloquear", desc: "Un buzón Inactivo queda bloqueado: no envía ni recibe, pero sus correos se conservan. Útil para suspender sin borrar nada." },
              { titulo: "Desbloquear", desc: "Tras más de 10 contraseñas equivocadas en 15 minutos el webmail bloquea el ingreso de ese buzón. La fila muestra «Bloqueado · N min» y el botón Desbloquear lo quita en el acto. Queda registrado en auditoría." },
              { titulo: "Verificación en dos pasos", desc: "La columna «2 pasos» indica si la cuenta la tiene activa (confirmada con un código) o sin activar. El filtro de arriba muestra solo las que la tienen o las que no, y el recuento es sobre las cuentas activas. La activa cada persona desde el webmail; el botón 2FA la restablece si perdió el teléfono." },
              { titulo: "Abrir buzón", desc: "Entra al webmail del usuario como administrador (impersonación) sin conocer su contraseña, para soporte o revisión. Queda registrado en auditoría." },
              { titulo: "Cambiar titular", desc: "Cuando un colaborador sale y otro toma su correo: cambia nombre, contraseña, firma y avisa a los contactos internos en un solo paso." },
              { titulo: "Eliminar", desc: "Borra el buzón y TODOS sus correos de forma permanente e irreversible. Si solo necesita suspender la cuenta, use Bloquear." },
            ]}
          />
          <button onClick={() => setImportar(!importar)} title="Crea muchos buzones a la vez desde un archivo CSV (correo, nombre, clave, cuota_mb, alias). Primero muestra una vista previa sin crear nada. Se registra en auditoría." className="px-3 py-1.5 border border-ms-blue text-ms-blue rounded text-sm hover:bg-ms-blue-lighter">Importar CSV</button>
          <button onClick={() => setShowForm(!showForm)} title="Crea un nuevo buzón de correo. El usuario podra enviar y recibir correos inmediatamente. Se registra en auditoria." className="px-3 py-1.5 bg-ms-blue text-white rounded text-sm hover:bg-ms-blue-dark">+ Nuevo buzón</button>
        </div>
      </div>

      <input placeholder="Buscar por nombre o email..." value={filter} onChange={(e) => setFilter(e.target.value)} title="Filtra la lista de buzones por nombre o dirección de correo."
        className="w-full px-3 py-2 border border-ms-gray-40 rounded text-sm bg-white focus:outline-none focus:border-ms-blue focus:ring-1 focus:ring-ms-blue" />
      <FiltroDosPasosBuzones valor={filtroDosPasos} onCambio={setFiltroDosPasos} resumen={dosPasos.resumen} mostrados={filtered.length} total={mailboxes.length} />

      {importar && <ImportarCsv onCerrar={() => setImportar(false)} onCreadas={load} />}

      {showForm && (
        <div className="bg-white rounded border border-ms-gray-30 p-5 space-y-4">
          {createError && (
            <div className="bg-red-50 border border-red-200 rounded p-3 text-sm text-red-700">{createError}</div>
          )}
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="text-xs font-medium text-ms-gray-90 mb-1 block">Dirección de correo *</label>
              <div className="flex items-stretch gap-1">
                <input placeholder="juan.perez" value={localParte} onChange={(e) => setLocalParte(e.target.value.toLowerCase())}
                  title="Nombre de la cuenta (lo que va antes de la arroba). Se convierte a minúsculas."
                  className="flex-1 min-w-0 px-3 py-2 border border-ms-gray-40 rounded text-sm focus:outline-none focus:border-ms-blue" />
                <span className="px-1 py-2 text-sm text-ms-gray-90 select-none">@</span>
                <input list="dominios-del-servidor" placeholder={dominios.length ? "dominio" : "sin dominios"} value={dominio}
                  onChange={(e) => setDominio(e.target.value.toLowerCase().trim())}
                  title="Dominio del buzón: solo los administrados por este servidor. Escribe para buscar en la lista."
                  className={`flex-1 min-w-0 px-3 py-2 border rounded text-sm focus:outline-none focus:border-ms-blue ${dominio && !dominios.includes(dominio) ? "border-red-400" : "border-ms-gray-40"}`} />
                <datalist id="dominios-del-servidor">
                  {dominios.map((d) => <option key={d} value={d} />)}
                </datalist>
              </div>
              <span className="text-[10px] text-ms-gray-60 mt-0.5 block">
                {form.username ? `Se creará: ${form.username}` : `${dominios.length} dominio(s) en este servidor; escribe en el segundo campo para buscar.`}
                {dominio && !dominios.includes(dominio) && <span className="text-red-500"> El dominio no está en este servidor.</span>}
              </span>
            </div>
            <div>
              <label className="text-xs font-medium text-ms-gray-90 mb-1 block">Nombre completo *</label>
              <input placeholder="Juan Perez" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })}
                title="Nombre completo del titular. Obligatorio. Aparecerá como remitente en los correos que envíe."
                className="w-full px-3 py-2 border border-ms-gray-40 rounded text-sm focus:outline-none focus:border-ms-blue" />
              <span className="text-[10px] text-ms-gray-60 mt-0.5 block">Aparece como remitente en los correos</span>
            </div>
            <div>
              <label className="text-xs font-medium text-ms-gray-90 mb-1 block">Contraseña *</label>
              <input type="password" autoComplete="new-password" placeholder="Mínimo 6 caracteres" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })}
                title="Contraseña inicial del buzón. Mínimo 6 caracteres. El usuario la usará para entrar al webmail y a IMAP/SMTP."
                className="w-full px-3 py-2 border border-ms-gray-40 rounded text-sm focus:outline-none focus:border-ms-blue" />
            </div>
            <div>
              <label className="text-xs font-medium text-ms-gray-90 mb-1 block">Confirmar contraseña *</label>
              <input type="password" autoComplete="new-password" placeholder="Repita la contraseña" value={form.password2} onChange={(e) => setForm({ ...form, password2: e.target.value })}
                title="Repita exactamente la misma contraseña para descartar errores de escritura. Si no coinciden, no se creará el buzón."
                className={`w-full px-3 py-2 border rounded text-sm focus:outline-none focus:border-ms-blue ${form.password2 && form.password !== form.password2 ? "border-red-400 bg-red-50" : "border-ms-gray-40"}`} />
              {form.password2 && form.password !== form.password2 && (
                <span className="text-[10px] text-red-500 mt-0.5 block">Las contraseñas no coinciden</span>
              )}
            </div>
            <div>
              <label className="text-xs font-medium text-ms-gray-90 mb-1 block">Cuota (MB)</label>
              <input type="number" placeholder="0" value={form.quota_mb} onChange={(e) => setForm({ ...form, quota_mb: +e.target.value })}
                title="Espacio máximo del buzón en megabytes. 0 = sin límite. Al llenarse la cuota, el buzón rechaza correos nuevos."
                className="w-full px-3 py-2 border border-ms-gray-40 rounded text-sm focus:outline-none focus:border-ms-blue" />
              <span className="text-[10px] text-ms-gray-60 mt-0.5 block">0 = sin límite. Ej: 2048 = 2 GB</span>
            </div>
            {driveCfg ? (
              <DrivePanel cfg={driveCfg} gb={driveGb} setGb={setDriveGb} persona={drivePersona} setPersona={setDrivePersona} />
            ) : (
              <p className="text-[11px] text-ms-gray-60 pt-2">
                El Drive (Almacén) no está conectado con el panel (falta ALMACEN_SECRETO_PANEL): el acceso se activa
                con la sesión del correo y la cuota es la de la organización.
              </p>
            )}
            {driveAviso && <p className="text-[11px] text-red-600">{driveAviso}</p>}
          </div>
          <div className="flex gap-2 pt-1">
            <button onClick={create} title="Crea el buzón con los datos ingresados. El usuario podrá enviar y recibir correos de inmediato. Se registra en auditoría." className="px-4 py-2 bg-ms-blue text-white rounded text-sm font-medium hover:bg-ms-blue-dark">Crear buzón</button>
            <button onClick={() => { setShowForm(false); setForm({ username: "", password: "", password2: "", name: "", quota_mb: 0 }); setCreateError(""); }} title="Cierra el formulario y descarta los datos ingresados. No se crea ningún buzón." className="px-4 py-2 border border-ms-gray-40 rounded text-sm text-ms-gray-90">Cancelar</button>
          </div>
        </div>
      )}

      {/* Drive de un buzón existente */}
      {driveUser && driveCfg && (
        <div className="bg-white rounded border-2 border-teal-300 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-teal-700">Drive (Almacén)</h2>
              <p className="text-xs text-ms-gray-90 mt-0.5">Correo: <span className="font-semibold text-ms-gray-130">{driveUser}</span></p>
            </div>
            <button onClick={() => setDriveUser(null)} className="text-ms-gray-60 hover:text-ms-gray-130 text-lg">×</button>
          </div>
          <DrivePanel cfg={driveCfg} correo={driveUser} onCerrar={() => setDriveUser(null)} />
        </div>
      )}

      {/* Panel de grupos del usuario */}
      {groupsUser && (
        <div className="bg-white rounded border-2 border-purple-300 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-purple-700">Membresía en grupos</h2>
              <p className="text-xs text-ms-gray-90 mt-0.5">Correo: <span className="font-semibold text-ms-gray-130">{groupsUser}</span></p>
            </div>
            <button onClick={() => setGroupsUser(null)} title="Cierra el panel de membresía en grupos. No modifica nada." className="text-ms-gray-60 hover:text-ms-gray-130 text-xs">Cerrar</button>
          </div>

          {groupsLoading ? (
            <div className="text-center text-ms-gray-60 text-sm py-4">Cargando...</div>
          ) : userGroups.length === 0 ? (
            <div className="text-center text-ms-gray-60 text-sm py-4">
              Este correo no pertenece a ningún grupo de distribución.
            </div>
          ) : (
            <div className="space-y-1">
              <p className="text-xs text-ms-gray-90">Miembro de <span className="font-bold text-purple-700">{userGroups.length}</span> grupo(s):</p>
              <table className="w-full text-sm">
                <thead className="bg-purple-50 border-b border-purple-200">
                  <tr>
                    <th className="text-left px-3 py-2 font-medium text-purple-800 text-xs">Grupo</th>
                    <th className="text-left px-3 py-2 font-medium text-purple-800 text-xs">Nombre</th>
                    <th className="text-center px-3 py-2 font-medium text-purple-800 text-xs">Enviar</th>
                    <th className="text-center px-3 py-2 font-medium text-purple-800 text-xs">Recibir</th>
                    <th className="text-center px-3 py-2 font-medium text-purple-800 text-xs">Estado</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ms-gray-30">
                  {userGroups.map((g: any) => (
                    <tr key={g.id} className="hover:bg-purple-50/50">
                      <td className="px-3 py-2 text-ms-blue font-medium">{g.address}</td>
                      <td className="px-3 py-2 text-ms-gray-60">{g.name || "-"}</td>
                      <td className="px-3 py-2 text-center">
                        <span className={`px-1.5 py-0.5 rounded text-[10px] font-medium ${g.can_send ? "bg-green-50 text-ms-green" : "bg-red-50 text-ms-red"}`}>
                          {g.can_send ? "Sí" : "No"}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-center">
                        <span className={`px-1.5 py-0.5 rounded text-[10px] font-medium ${g.receive ? "bg-green-50 text-ms-green" : "bg-red-50 text-ms-red"}`}>
                          {g.receive ? "Sí" : "No"}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-center">
                        <span className={`px-1.5 py-0.5 rounded text-[10px] font-medium ${g.active ? "bg-green-50 text-ms-green" : "bg-red-50 text-ms-red"}`}>
                          {g.active ? "Activo" : "Inactivo"}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Panel de cambiar titular */}
      {titularUser && (
        <div className="bg-white rounded border-2 border-ms-orange p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-ms-orange">Cambiar titular de cuenta</h2>
              <p className="text-xs text-ms-gray-90 mt-0.5">Buzón: <span className="font-semibold text-ms-gray-130">{titularUser}</span> — Titular actual: <span className="font-semibold">{mailboxes.find(m => m.username === titularUser)?.name || "-"}</span></p>
            </div>
            <button onClick={closeTitular} title="Cierra el panel sin hacer cambios." className="text-ms-gray-60 hover:text-ms-gray-130 text-xs">Cerrar</button>
          </div>

          <div className="bg-yellow-50 border border-yellow-200 rounded p-3 text-xs text-yellow-800">
            <strong>Que hace esta funcion:</strong> Cuando un colaborador sale de la empresa y otro toma su correo, esta funcion cambia el nombre, la contraseña, actualiza la firma y notifica a los contactos para que sus clientes de correo actualicen el nombre en cache.
          </div>

          {titularResult ? (
            <div className="bg-green-50 border border-green-200 rounded p-4 space-y-2">
              <h3 className="text-sm font-semibold text-ms-green">Cambio de titular completado</h3>
              <div className="text-xs text-ms-gray-130 space-y-1">
                <p>Nombre anterior: <span className="line-through text-ms-gray-60">{titularResult.old_name}</span></p>
                <p>Nombre nuevo: <span className="font-semibold">{titularResult.new_name}</span></p>
                <p>Contraseña: <span className="font-semibold text-ms-green">Cambiada</span></p>
                <p>Firma: {titularResult.signature_updated ? <span className="text-ms-green font-semibold">Actualizada</span> : <span className="text-ms-gray-60">Sin plantilla asignada</span>}</p>
                <p>Notificacion: {titularResult.notification_sent ? <span className="text-ms-green font-semibold">Enviada a {titularResult.recipients_count} contactos</span> : <span className="text-ms-gray-60">No enviada</span>}</p>
              </div>
              <p className="text-[10px] text-ms-gray-60 mt-2">Todo registrado en auditoria. Puede revertir restaurando el nombre anterior desde esta misma página.</p>
              <button onClick={closeTitular} title="Cierra el resumen del cambio de titular ya aplicado y limpia el formulario." className="px-3 py-1.5 bg-ms-blue text-white rounded text-xs mt-2">Cerrar</button>
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-[10px] font-medium text-ms-gray-90 mb-1 block">Nombre del nuevo titular *</label>
                <input value={titularForm.new_name} onChange={(e) => setTitularForm({ ...titularForm, new_name: e.target.value })}
                  placeholder="Nombre completo del nuevo titular"
                  title="Nombre que aparecera como remitente en los correos. Obligatorio."
                  className="w-full px-3 py-2 border border-ms-gray-40 rounded text-sm focus:outline-none focus:border-ms-blue" />
              </div>
              <div>
                <label className="text-[10px] font-medium text-ms-gray-90 mb-1 block">Cargo</label>
                <input value={titularForm.new_cargo} onChange={(e) => setTitularForm({ ...titularForm, new_cargo: e.target.value })}
                  placeholder="Ej: Coordinador de Proyectos"
                  title="Cargo del nuevo titular. Se usa en la firma si tiene plantilla."
                  className="w-full px-3 py-2 border border-ms-gray-40 rounded text-sm focus:outline-none focus:border-ms-blue" />
              </div>
              <div>
                <label className="text-[10px] font-medium text-ms-gray-90 mb-1 block">Nueva contraseña *</label>
                <input type="password" autoComplete="new-password" value={titularForm.new_password} onChange={(e) => setTitularForm({ ...titularForm, new_password: e.target.value })}
                  placeholder="Mínimo 6 caracteres"
                  title="Contraseña para el nuevo titular. El anterior titular perdera acceso inmediatamente."
                  className="w-full px-3 py-2 border border-ms-gray-40 rounded text-sm focus:outline-none focus:border-ms-blue" />
              </div>
              <div>
                <label className="text-[10px] font-medium text-ms-gray-90 mb-1 block">Confirmar contraseña *</label>
                <input type="password" autoComplete="new-password" value={titularForm.new_password2} onChange={(e) => setTitularForm({ ...titularForm, new_password2: e.target.value })}
                  placeholder="Repita la contraseña"
                  title="Escriba la misma contraseña para verificar que no hay errores de escritura."
                  className={`w-full px-3 py-2 border rounded text-sm focus:outline-none focus:border-ms-blue ${titularForm.new_password2 && titularForm.new_password !== titularForm.new_password2 ? "border-ms-red bg-red-50" : "border-ms-gray-40"}`} />
                {titularForm.new_password2 && titularForm.new_password !== titularForm.new_password2 && (
                  <span className="text-[10px] text-ms-red">Las contraseñas no coinciden</span>
                )}
              </div>
              <div>
                <label className="text-[10px] font-medium text-ms-gray-90 mb-1 block">Teléfono</label>
                <input value={titularForm.new_phone} onChange={(e) => setTitularForm({ ...titularForm, new_phone: e.target.value })}
                  placeholder="Ej: +593 99 123 4567"
                  title="Teléfono del nuevo titular. Se usa en la firma si tiene plantilla."
                  className="w-full px-3 py-2 border border-ms-gray-40 rounded text-sm focus:outline-none focus:border-ms-blue" />
              </div>
              <div className="flex items-end pb-2">
                <label className="flex items-center gap-2 text-sm text-ms-gray-130">
                  <input type="checkbox" checked={titularForm.send_notification} onChange={(e) => setTitularForm({ ...titularForm, send_notification: e.target.checked })}
                    title="Envia un correo a todos los companeros informando el cambio de titular. Esto fuerza a los clientes de correo a actualizar el nombre en cache."
                    className="accent-ms-blue" />
                  <span className="text-xs">Notificar a contactos internos</span>
                </label>
              </div>
              {titularForm.send_notification && (
                <div className="col-span-2">
                  <label className="text-[10px] font-medium text-ms-gray-90 mb-1 block">Mensaje personalizado (opcional)</label>
                  <textarea value={titularForm.notification_message} onChange={(e) => setTitularForm({ ...titularForm, notification_message: e.target.value })}
                    rows={3} placeholder="Dejar vacio para usar el mensaje predeterminado: 'Les informamos que el buzón ha sido asignado a [nombre]...'"
                    title="Si deja vacio, se envia un mensaje estandar informando el cambio. Si escribe algo, se usa este texto."
                    className="w-full px-3 py-2 border border-ms-gray-40 rounded text-xs focus:outline-none focus:border-ms-blue" />
                </div>
              )}
              <div className="col-span-2 flex gap-2 pt-2">
                <button onClick={cambiarTitular} disabled={titularLoading}
                  title="Ejecuta el cambio de titular: nombre, contraseña, firma y notificación. TODO queda registrado en auditoria para poder revertirlo."
                  className="px-4 py-2 bg-ms-orange text-white rounded text-sm font-medium hover:bg-orange-700 disabled:opacity-50">
                  {titularLoading ? "Procesando..." : "Cambiar titular"}
                </button>
                <button onClick={closeTitular} title="Cancela sin hacer cambios." className="px-4 py-2 border border-ms-gray-40 rounded text-sm text-ms-gray-90">Cancelar</button>
              </div>
            </div>
          )}
        </div>
      )}

      <div className="bg-white rounded border border-ms-gray-30 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-ms-gray-20 border-b border-ms-gray-30">
            <tr>
              <th className="text-left px-4 py-2.5 font-medium text-ms-gray-90 text-xs">Email</th>
              <th className="text-left px-4 py-2.5 font-medium text-ms-gray-90 text-xs">Nombre</th>
              <th className="text-left px-4 py-2.5 font-medium text-ms-gray-90 text-xs">Dominio</th>
              <th className="text-center px-4 py-2.5 font-medium text-ms-gray-90 text-xs">Cuota</th>
              <th className="text-center px-4 py-2.5 font-medium text-ms-gray-90 text-xs">Uso</th>
              <th className="text-center px-4 py-2.5 font-medium text-ms-gray-90 text-xs" title="Activo = puede enviar/recibir. Inactivo = bloqueado.">Estado</th>
              <th className="text-center px-4 py-2.5 font-medium text-ms-gray-90 text-xs" title="Verificación en dos pasos del webmail: Activa o Sin activar.">2 pasos</th>
              <th className="text-right px-4 py-2.5 font-medium text-ms-gray-90 text-xs">Acciones</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-ms-gray-30">
            {filtered.map((m) => (
              <tr key={m.username} className="hover:bg-ms-blue-lighter/50">
                <td className="px-4 py-2.5 font-medium text-ms-gray-130">{m.username}</td>
                <td className="px-4 py-2.5 text-ms-gray-60">{m.name || "-"}</td>
                <td className="px-4 py-2.5 text-ms-gray-60">{m.domain}</td>
                <td className="px-4 py-2.5 text-center text-xs">{formatQuota(m.quota)}</td>
                <td className="px-4 py-2.5 text-center text-xs">
                  {quotas[m.username] ? (
                    <div title={`${quotas[m.username].messages} mensajes`}>
                      <span className={`font-medium ${quotas[m.username].percent > 90 ? "text-ms-red" : quotas[m.username].percent > 70 ? "text-yellow-600" : "text-ms-gray-90"}`}>
                        {(quotas[m.username].used_bytes / 1048576).toFixed(0)} MB
                      </span>
                      {quotas[m.username].limit_bytes > 0 && (
                        <div className="w-16 h-1.5 bg-ms-gray-30 rounded-full mt-0.5 mx-auto">
                          <div className={`h-full rounded-full ${quotas[m.username].percent > 90 ? "bg-ms-red" : quotas[m.username].percent > 70 ? "bg-yellow-500" : "bg-ms-green"}`} style={{width: `${Math.min(quotas[m.username].percent, 100)}%`}} />
                        </div>
                      )}
                    </div>
                  ) : <span className="text-ms-gray-40">—</span>}
                </td>
                <td className="px-4 py-2.5 text-center">
                  <button onClick={() => toggle(m.username)} title={m.active ? "Clic para DESACTIVAR. El usuario no podra enviar ni recibir. Se registra en auditoria." : "Clic para ACTIVAR. El usuario podra enviar y recibir. Se registra en auditoria."} className={`px-2 py-0.5 rounded text-[10px] font-medium ${m.active ? "bg-green-50 text-ms-green" : "bg-red-50 text-ms-red"}`}>
                    {m.active ? "Activo" : "Inactivo"}
                  </button>
                </td>
                <td className="px-4 py-2.5 text-center"><DistintivoDosPasos activa={m.dos_pasos} desde={m.dos_pasos_desde} obligatoria={m.dos_pasos_obligatoria} /></td>
                <td className="px-4 py-2.5 text-right space-x-1">
                  <BotonDesbloqueo username={m.username} estado={bloqueos.mapa[m.username]} onHecho={bloqueos.recargar} />
                  <button onClick={() => impersonate(m.username)}
                    title="Abrir el buzón de este usuario en el webmail como administrador"
                    className="text-green-600 hover:underline text-xs font-medium">Abrir buzón</button>
                  <button onClick={() => toggle(m.username)}
                    title={m.active ? "Bloquear cuenta: no podrá enviar ni recibir" : "Desbloquear cuenta"}
                    className={`${m.active ? "text-yellow-600" : "text-green-600"} hover:underline text-xs`}>{m.active ? "Bloquear" : "Activar"}</button>
                  <button onClick={() => openEditBox(m)}
                    title="Editar nombre, cuota, teléfono y correo alterno de este buzón"
                    className="text-ms-blue hover:underline text-xs">Editar</button>
                  <button onClick={() => { setEditPw(editPw === m.username ? null : m.username); setNewPw(""); setNewPw2(""); }}
                    title="Abre el formulario para asignar una nueva contraseña a este buzón. La actual dejará de funcionar al confirmar."
                    className="text-ms-blue hover:underline text-xs">Contraseña</button>
                  <button onClick={() => restablecer2fa(m.username)}
                    title="Restablece el segundo factor de este buzón (teléfono perdido). Solo superadministradores que entraron con su propio segundo factor. Cierra las sesiones de la persona."
                    className="text-ms-blue hover:underline text-xs">2FA</button>
                  {driveCfg && (
                    <button onClick={() => setDriveUser(driveUser === m.username ? null : m.username)}
                      title="Cuota del Drive y vínculo con una persona del directorio para este buzón"
                      className={`${driveUser === m.username ? "text-teal-700 font-semibold" : "text-teal-600"} hover:underline text-xs`}>Drive</button>
                  )}
                  <button onClick={() => loadUserGroups(m.username)}
                    title="Ver en qué grupos de distribución está este correo"
                    className={`${groupsUser === m.username ? "text-purple-700 font-semibold" : "text-purple-600"} hover:underline text-xs`}>Grupos</button>
                  <button onClick={() => { setTitularUser(titularUser === m.username ? null : m.username); setTitularResult(null); setTitularForm({ new_name: "", new_password: "", new_password2: "", new_cargo: "", new_phone: "", send_notification: true, notification_message: "" }); }}
                    title="Abre el panel para cambiar el titular del buzón: nombre, contraseña, firma y notificación a contactos. Útil cuando otra persona toma este correo."
                    className="text-ms-orange hover:underline text-xs">Titular</button>
                  <button onClick={() => del(m.username)}
                    title="Elimina el buzón y TODOS sus correos permanentemente"
                    className="text-ms-red hover:underline text-xs">Eliminar</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {/* Ventana emergente: antes el formulario salía debajo de toda la tabla y, con cientos de buzones,
            parecía que el botón «Contraseña» no hacía nada (01/10/2026). */}
        {editPw && (
          <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={() => setEditPw(null)}>
          <form onClick={(e) => e.stopPropagation()} onSubmit={(e) => { e.preventDefault(); changePw(editPw); }} className="p-5 bg-white rounded border border-ms-gray-30 w-[32rem] max-w-[95vw] space-y-2">
            <span className="text-sm font-medium text-ms-gray-130">Cambiar contraseña de: {editPw}</span>
            <input type="hidden" name="username" autoComplete="username" value={editPw || ""} />
            <div className="flex items-center gap-2">
              <input type={verPw ? "text" : "password"} autoFocus placeholder="Nueva contraseña" value={newPw} onChange={(e) => setNewPw(e.target.value)}
                autoComplete="new-password" title="Escriba la nueva contraseña. Mínimo 6 caracteres."
                className="px-3 py-1.5 border border-ms-gray-40 rounded text-sm flex-1 min-w-0 focus:outline-none focus:border-ms-blue" />
              <input type={verPw ? "text" : "password"} placeholder="Confirmar contraseña" value={newPw2} onChange={(e) => setNewPw2(e.target.value)}
                autoComplete="new-password" title="Repita la contraseña para confirmar."
                className={`px-3 py-1.5 border rounded text-sm flex-1 min-w-0 focus:outline-none focus:border-ms-blue ${newPw2 && newPw !== newPw2 ? "border-ms-red bg-red-50" : "border-ms-gray-40"}`} />
              <button type="button" onClick={() => setVerPw(!verPw)} aria-label={verPw ? "Ocultar contraseña" : "Ver contraseña"}
                title={verPw ? "Ocultar la contraseña escrita." : "Ver la contraseña escrita para comprobarla antes de aplicarla."}
                className="px-2 py-1.5 border border-ms-gray-40 rounded text-sm text-ms-gray-90 shrink-0">{verPw ? "Ocultar" : "Ver"}</button>
            </div>
            <p className="text-[11px] text-ms-gray-60">Al cambiar la contraseña la cuenta queda activa y sin bloqueo por intentos fallidos.</p>
            <div className="flex items-center justify-end gap-2 pt-1">
              <button type="button" onClick={() => { setEditPw(null); setVerPw(false); }}
                title="Cancela sin cambiar la contraseña."
                className="px-4 py-1.5 border border-ms-gray-40 rounded text-sm text-ms-gray-90">Cancelar</button>
              <button type="submit"
                title="Aplica la nueva contraseña inmediatamente, activa la cuenta y quita el bloqueo por intentos fallidos. Se registra en auditoría."
                className="px-4 py-1.5 bg-ms-blue text-white rounded text-sm">Cambiar</button>
            </div>
            {newPw2 && newPw !== newPw2 && <span className="text-[10px] text-ms-red">Las contraseñas no coinciden</span>}
          </form>
          </div>
        )}
      </div>

      {editBox && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={() => setEditBox(null)}>
          <div className="bg-white rounded border border-ms-gray-30 p-5 w-[26rem] space-y-3" onClick={(e) => e.stopPropagation()}>
            <h2 className="text-base font-semibold text-ms-gray-130">Editar buzón: {editBox.username}</h2>
            <div>
              <label className="block text-xs text-ms-gray-90 mb-1">Nombre para mostrar</label>
              <input value={editBoxForm.name} onChange={(e) => setEditBoxForm({ ...editBoxForm, name: e.target.value })} title="Nombre visible del titular. Aparece como remitente en los correos enviados." className="w-full px-3 py-2 border border-ms-gray-40 rounded text-sm focus:outline-none focus:border-ms-blue" />
            </div>
            <div>
              <label className="block text-xs text-ms-gray-90 mb-1">Cuota en MB (0 = sin límite)</label>
              <input type="number" min={0} value={editBoxForm.quota_mb} onChange={(e) => setEditBoxForm({ ...editBoxForm, quota_mb: +e.target.value })} title="Espacio máximo del buzón en MB. 0 = sin límite." className="w-full px-3 py-2 border border-ms-gray-40 rounded text-sm focus:outline-none focus:border-ms-blue" />
            </div>
            <div>
              <label className="block text-xs text-ms-gray-90 mb-1">Teléfono</label>
              <input value={editBoxForm.phone} onChange={(e) => setEditBoxForm({ ...editBoxForm, phone: e.target.value })} title="Teléfono de contacto del titular. Dato informativo; puede usarse en la firma." className="w-full px-3 py-2 border border-ms-gray-40 rounded text-sm focus:outline-none focus:border-ms-blue" />
            </div>
            <div>
              <label className="block text-xs text-ms-gray-90 mb-1">Correo alterno (recuperación)</label>
              <input value={editBoxForm.email_other} onChange={(e) => setEditBoxForm({ ...editBoxForm, email_other: e.target.value })} title="Correo alterno personal del titular. Se usa para recuperación de contraseña." className="w-full px-3 py-2 border border-ms-gray-40 rounded text-sm focus:outline-none focus:border-ms-blue" />
            </div>
            <div className="border-t border-ms-gray-30 pt-3">
              <label className="block text-xs text-ms-gray-90 mb-1">Nombre del remitente (lo ven quienes reciben el correo)</label>
              <input value={nombreRemEdit} onChange={(e) => setNombreRemEdit(e.target.value)} title="Nombre visible en el remitente, la firma y el calendario de este buzón. En un buzón de cargo sale de la nómina: la persona que hoy ocupa el cargo." className="w-full px-3 py-2 border border-ms-gray-40 rounded text-sm focus:outline-none focus:border-ms-blue" />
              <div className="flex items-center justify-between mt-1 gap-2">
                <span className="text-[11px] text-ms-gray-90">{nombreRem.fuente === "manual" ? "Fijado a mano (prioridad sobre la nómina)" : nombreRem.fuente === "nomina" ? "Automático: persona del cargo (nómina)" : nombreRem.fuente === "cargo" ? "Automático: nombre del cargo" : "Automático desde la nómina"}</span>
                <div className="flex gap-3 shrink-0">
                  {nombreRem.fuente === "manual" && <button onClick={volverNomina} title="Devuelve el control a la nómina: el nombre volverá a actualizarse solo cuando cambie la persona del cargo." className="text-[11px] text-ms-blue underline">Volver al de la nómina</button>}
                  <button onClick={guardarNombreRem} title="Fija este nombre a mano para el buzón (tiene prioridad sobre la nómina)." className="text-[11px] text-ms-blue underline">Fijar a mano</button>
                </div>
              </div>
            </div>
            <CuentasAsignadasBuzon persona={editBox.username} />
            {editBoxError && <div className="text-ms-red text-xs">{editBoxError}</div>}
            <div className="flex gap-2 justify-end">
              <button onClick={() => setEditBox(null)} title="Cierra la ventana sin guardar. Se descartan los cambios." className="px-4 py-2 border border-ms-gray-40 rounded text-sm text-ms-gray-90">Cancelar</button>
              <button onClick={saveEditBox} title="Guarda los cambios del buzón. Se registra en auditoria." className="px-4 py-2 bg-ms-blue text-white rounded text-sm hover:bg-ms-blue-dark">Guardar</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
