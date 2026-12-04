function alertaAdmin(txt, err = false) {
  const el = document.getElementById("admin_alerta");
  if (!el) return;
  el.textContent = txt;
  el.className = err
    ? "rounded-xl px-3 py-2 text-xs font-medium bg-red-50 dark:bg-red-500/15 text-red-700 dark:text-red-300 border border-red-200 dark:border-red-500/40"
    : "rounded-xl px-3 py-2 text-xs font-medium bg-emerald-50 dark:bg-emerald-500/20 text-emerald-900 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-500/40";
}

async function cargarUsuariosAdmin() {
  const data = await consultarApi("/api/admin/usuarios", {}, "Cargando usuarios...");
  const lista = data.usuarios || [];
  document.getElementById("admin_total_usuarios").textContent = `${lista.length} usuarios`;
  const uActual = (obtenerUsuarioActual() || {}).usuario || "";
  const tbody = document.getElementById("tabla_admin_usuarios");
  tbody.innerHTML = lista.map((u) => {
    const esMio = u.usuario === uActual;
    const badgeEstado = u.activo
      ? '<span class="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-100 dark:bg-emerald-500/20 text-emerald-800 dark:text-emerald-300">Activo</span>'
      : '<span class="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-neutral-200 dark:bg-neutral-700 text-neutral-700 dark:text-neutral-300">Inactivo</span>';
    const badgeRol = u.rol === "admin"
      ? '<span class="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-neutral-900 dark:bg-emerald-500 text-white dark:text-neutral-950">admin</span>'
      : '<span class="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-neutral-100 dark:bg-neutral-800 text-neutral-700 dark:text-neutral-300">usuario</span>';
    const acc = esMio ? '<span class="text-[11px] text-neutral-400 italic">Sesión actual</span>' : `
      <div class="inline-flex items-center gap-1.5">
        <button type="button" data-estado="${u.id}" data-nuevo="${u.activo ? 0 : 1}" class="px-2 py-1 rounded-lg border border-neutral-200 dark:border-neutral-700 hover:bg-neutral-100 dark:hover:bg-neutral-800 text-[11px]">${u.activo ? "Desactivar" : "Activar"}</button>
        <button type="button" data-rol="${u.id}" data-nuevo="${u.rol === 'admin' ? 'usuario' : 'admin'}" class="px-2 py-1 rounded-lg border border-neutral-200 dark:border-neutral-700 hover:bg-neutral-100 dark:hover:bg-neutral-800 text-[11px]">${u.rol === "admin" ? "Hacer usuario" : "Hacer admin"}</button>
        <button type="button" data-pwd="${u.id}" data-nom="${u.usuario}" class="px-2 py-1 rounded-lg border border-neutral-200 dark:border-neutral-700 hover:bg-neutral-100 dark:hover:bg-neutral-800 text-[11px]">Clave</button>
        <button type="button" data-del="${u.id}" data-nom="${u.usuario}" class="px-2 py-1 rounded-lg border border-red-200 dark:border-red-500/30 text-red-700 dark:text-red-300 hover:bg-red-50 dark:hover:bg-red-500/20 text-[11px]">Eliminar</button>
      </div>`;
    return `<tr class="hover:bg-neutral-50 dark:hover:bg-neutral-800/60">
      <td class="py-2.5 px-3 text-neutral-500">${u.id}</td>
      <td class="py-2.5 px-3 font-semibold">${escaparHtml(u.usuario)}</td>
      <td class="py-2.5 px-3">${badgeRol}</td>
      <td class="py-2.5 px-3 text-center">${badgeEstado}</td>
      <td class="py-2.5 px-3 text-neutral-500 whitespace-nowrap">${u.creado_en}</td>
      <td class="py-2.5 px-3 text-right whitespace-nowrap">${acc}</td>
    </tr>`;
  }).join("");

  tbody.querySelectorAll("button[data-estado]").forEach((b) => b.onclick = async () => {
    await apiFetch(`/api/admin/usuarios/${b.dataset.estado}/estado`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ activo: b.dataset.nuevo === "1" }) });
    limpiarCacheNavegador();
    await cargarUsuariosAdmin();
  });
  tbody.querySelectorAll("button[data-rol]").forEach((b) => b.onclick = async () => {
    await apiFetch(`/api/admin/usuarios/${b.dataset.rol}/rol`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rol: b.dataset.nuevo }) });
    limpiarCacheNavegador();
    await cargarUsuariosAdmin();
  });
  tbody.querySelectorAll("button[data-pwd]").forEach((b) => b.onclick = async () => {
    const np = prompt(`Nueva contraseña para ${b.dataset.nom} (mínimo 4 caracteres):`);
    if (!np) return;
    const r = await apiFetch(`/api/admin/usuarios/${b.dataset.pwd}/password`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password: np }) });
    if (!r.ok) {
      const d = await r.json();
      alertaAdmin(d.detail || "No se pudo cambiar la contraseña.", true);
      return;
    }
    alertaAdmin(`Contraseña actualizada para ${b.dataset.nom}.`);
  });
  tbody.querySelectorAll("button[data-del]").forEach((b) => b.onclick = async () => {
    if (!confirm(`¿Eliminar al usuario ${b.dataset.nom}?`)) return;
    await apiFetch(`/api/admin/usuarios/${b.dataset.del}`, { method: "DELETE" });
    limpiarCacheNavegador();
    alertaAdmin(`Usuario ${b.dataset.nom} eliminado.`);
    await cargarUsuariosAdmin();
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  document.getElementById("form_crear_usuario").onsubmit = async (e) => {
    e.preventDefault();
    const r = await apiFetch("/api/admin/usuarios", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ usuario: document.getElementById("nuevo_usuario").value, password: document.getElementById("nuevo_password").value, rol: document.getElementById("nuevo_rol").value })
    });
    const d = await r.json();
    if (!r.ok) { alertaAdmin(d.detail || "Error al crear usuario.", true); return; }
    document.getElementById("nuevo_usuario").value = "";
    document.getElementById("nuevo_password").value = "";
    alertaAdmin(`Usuario ${d.usuario.usuario} registrado correctamente.`);
    limpiarCacheNavegador();
    await cargarUsuariosAdmin();
  };
  await cargarUsuariosAdmin();
});