const estadoDT = { regiones: [], dias_semana: [], trimestres: [] };

function relojDT() {
  const n = new Date();
  const pad = (x) => String(x).padStart(2, "0");
  document.getElementById("k_dt_now").textContent = n.toLocaleString("es-PE", { hour12: false });
  document.getElementById("k_dt_today").textContent = n.toLocaleDateString("es-PE");
  document.getElementById("k_dt_utcnow").textContent = `${pad(n.getUTCDate())}/${pad(n.getUTCMonth()+1)}/${n.getUTCFullYear()} ${pad(n.getUTCHours())}:${pad(n.getUTCMinutes())}:${pad(n.getUTCSeconds())}`;
  document.getElementById("k_dt_utctoday").textContent = `${pad(n.getUTCDate())}/${pad(n.getUTCMonth()+1)}/${n.getUTCFullYear()}`;
}

function limpiarDT() {
  estadoDT.regiones.length = 0; estadoDT.dias_semana.length = 0; estadoDT.trimestres.length = 0;
  document.getElementById("f_dt_region").value = "";
  actualizarDT();
}

async function actualizarDT() {
  renderizarChipsActivos("chips_dt", [
    { etiqueta: "Región", lista: estadoDT.regiones, extra: () => { document.getElementById("f_dt_region").value = estadoDT.regiones[0] || ""; } },
    { etiqueta: "Día Semana", lista: estadoDT.dias_semana },
    { etiqueta: "Trimestre", lista: estadoDT.trimestres }
  ], actualizarDT, limpiarDT);

  const d = await consultarApi("/api/dax-tiempo", estadoDT);
  const k = d.kpis;
  document.getElementById("k_dt_diff").textContent = `${k.rango_anios} años`;
  document.getElementById("k_dt_yf").textContent = formatearDecimal(k.anios_exactos);
  document.getElementById("k_dt_rango").textContent = `YEARFRAC (${k.fecha_min} a ${k.fecha_max})`;
  document.getElementById("k_dt_meses").textContent = k.total_meses;
  document.getElementById("k_dt_comp").textContent = k.meses_completos;
  document.getElementById("badge_dt_total").textContent = `${k.total_meses} meses`;

  const tb = document.getElementById("tbody_dt");
  tb.innerHTML = d.filas.map((f) => {
    const diaAct = estadoDT.dias_semana.includes(String(f.dia_semana));
    const qAct = estadoDT.trimestres.includes(String(f.trimestre));
    const clsDia = diaAct
      ? "px-2 py-0.5 rounded-full text-[11px] bg-emerald-700 text-white font-semibold cursor-pointer"
      : "px-2 py-0.5 rounded-full text-[11px] bg-neutral-100 dark:bg-neutral-800 hover:bg-emerald-100 dark:hover:bg-emerald-500/20 cursor-pointer";
    const clsQ = qAct
      ? "px-2 py-0.5 rounded-full text-[11px] bg-emerald-700 text-white font-semibold cursor-pointer"
      : "px-2 py-0.5 rounded-full text-[11px] bg-neutral-100 dark:bg-neutral-800 hover:bg-emerald-100 dark:hover:bg-emerald-500/20 cursor-pointer";
    return `<tr class="hover:bg-neutral-50 dark:hover:bg-neutral-800/60">
      <td class="py-1.5 px-1.5 font-semibold">${f.periodo}</td>
      <td class="py-1.5 px-1.5">${f.fecha}</td>
      <td class="py-1.5 px-1.5 text-center"><button type="button" class="${clsDia}" data-dia="${f.dia_semana}">${f.dia_semana}</button></td>
      <td class="py-1.5 px-1.5">${f.semestre_sig}</td>
      <td class="py-1.5 px-1.5">${f.fin_mes}</td>
      <td class="py-1.5 px-1.5 text-center"><button type="button" class="${clsQ}" data-q="${f.trimestre}">Q${f.trimestre}</button></td>
      <td class="py-1.5 px-1.5 text-right font-medium">${formatearEntero(f.denuncias)}</td>
    </tr>`;
  }).join("");

  tb.querySelectorAll("button[data-dia]").forEach((b) => b.onclick = () => { alternarFiltro(estadoDT.dias_semana, b.dataset.dia); actualizarDT(); });
  tb.querySelectorAll("button[data-q]").forEach((b) => b.onclick = () => { alternarFiltro(estadoDT.trimestres, b.dataset.q); actualizarDT(); });
}

document.addEventListener("DOMContentLoaded", async () => {
  const opc = await consultarApi("/api/filtros");
  renderizarSelectMultiple("f_dt_region", opc.regiones, "Todas las regiones");
  document.getElementById("f_dt_region").onchange = (e) => { estadoDT.regiones.length = 0; if (e.target.value) estadoDT.regiones.push(e.target.value); actualizarDT(); };
  document.getElementById("btn_limpiar_dt").onclick = limpiarDT;
  aplicarFiltrosPdfEnObjeto(estadoDT, ["regiones", "dias_semana", "trimestres"]);
  document.getElementById("f_dt_region").value = estadoDT.regiones[0] || "";
  relojDT();
  setInterval(relojDT, 1000);
  await actualizarDT();
});
registrarExportador(() => ({ vista: "indicadores_dax_tiempo", filtros: estadoDT }));