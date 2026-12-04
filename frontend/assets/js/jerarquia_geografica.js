const estadoJG = { anios: [], regiones: [], provincias: [], distritos: [], modalidades: [], expReg: new Set(), expProv: new Set(), datos: null };
let opcJG = null;

function syncJG() {
  document.getElementById("f_jg_anio").value = estadoJG.anios[0] || "";
  if (opcJG) renderizarBotonesFiltro("f_jg_mod", opcJG.modalidades, estadoJG.modalidades, actualizarJG);
}

function limpiarJG() {
  estadoJG.anios.length = 0; estadoJG.regiones.length = 0; estadoJG.provincias.length = 0; estadoJG.distritos.length = 0; estadoJG.modalidades.length = 0;
  syncJG(); actualizarJG();
}

function renderMatrizJG() {
  const d = estadoJG.datos;
  if (!d) return;
  let html = "";
  d.matriz.forEach((r) => {
    const abR = estadoJG.expReg.has(r.region);
    const actR = estadoJG.regiones.includes(r.region);
    const clsR = actR
      ? "bg-emerald-100/80 dark:bg-emerald-500/25 ring-1 ring-inset ring-emerald-600 font-semibold cursor-pointer"
      : "bg-neutral-50 dark:bg-neutral-800/60 hover:bg-neutral-100 dark:hover:bg-neutral-800 font-semibold cursor-pointer";
    html += `<tr data-reg="${r.region}" class="${clsR}">
      <td class="py-2 px-2"><button type="button" data-er="${r.region}" class="w-5 h-5 mr-1 rounded border border-neutral-300 dark:border-neutral-600 text-[10px]">${abR ? "-" : "+"}</button>${r.region}</td>
      <td class="py-2 px-2 text-right">${formatearEntero(r.denuncias)}</td>
      <td class="py-2 px-2 text-right">${formatearPct(r.participacion, 1)}</td>
      <td class="py-2 px-2 text-right">${formatearDecimal(r.prom_mensual, 1)}</td>
    </tr>`;
    if (abR) {
      r.provincias.forEach((p) => {
        const keyP = `${r.region}|${p.provincia}`;
        const abP = estadoJG.expProv.has(keyP);
        const actP = estadoJG.provincias.includes(p.provincia);
        const clsP = actP
          ? "bg-emerald-50 dark:bg-emerald-500/20 ring-1 ring-inset ring-emerald-500 cursor-pointer"
          : "cursor-pointer hover:bg-neutral-50 dark:hover:bg-neutral-800/30";
        html += `<tr data-prov="${p.provincia}" class="${clsP}">
          <td class="py-1.5 px-2 pl-6 font-medium"><button type="button" data-ep="${keyP}" class="w-4 h-4 mr-1 rounded border border-neutral-300 dark:border-neutral-600 text-[10px]">${abP ? "-" : "+"}</button>${p.provincia}</td>
          <td class="py-1.5 px-2 text-right">${formatearEntero(p.denuncias)}</td>
          <td class="py-1.5 px-2 text-right">${formatearPct(p.participacion, 1)}</td>
          <td class="py-1.5 px-2 text-right">${formatearDecimal(p.prom_mensual, 1)}</td>
        </tr>`;
        if (abP) {
          p.distritos.forEach((ds) => {
            const actD = estadoJG.distritos.includes(ds.distrito);
            const clsD = actD
              ? "bg-emerald-50 dark:bg-emerald-500/15 font-semibold text-emerald-900 dark:text-emerald-300 cursor-pointer"
              : "cursor-pointer text-neutral-600 dark:text-neutral-400 hover:bg-emerald-50/40 dark:hover:bg-neutral-800/30";
            html += `<tr data-dist="${ds.distrito}" class="${clsD}">
              <td class="py-1 px-2 pl-12">${ds.distrito} <span class="text-[10px] text-neutral-400">(${ds.ubigeo})</span></td>
              <td class="py-1 px-2 text-right">${formatearEntero(ds.denuncias)}</td>
              <td class="py-1 px-2 text-right">${formatearPct(ds.participacion, 2)}</td>
              <td class="py-1 px-2 text-right">${formatearDecimal(ds.prom_mensual, 1)}</td>
            </tr>`;
          });
        }
      });
    }
  });
  const tbody = document.getElementById("tabla_jg_matriz");
  tbody.innerHTML = html;
  tbody.querySelectorAll("button[data-er]").forEach((b) => b.onclick = (e) => { e.stopPropagation(); const v = b.dataset.er; estadoJG.expReg.has(v) ? estadoJG.expReg.delete(v) : estadoJG.expReg.add(v); renderMatrizJG(); });
  tbody.querySelectorAll("button[data-ep]").forEach((b) => b.onclick = (e) => { e.stopPropagation(); const v = b.dataset.ep; estadoJG.expProv.has(v) ? estadoJG.expProv.delete(v) : estadoJG.expProv.add(v); renderMatrizJG(); });
  tbody.querySelectorAll("tr[data-reg]").forEach((tr) => tr.onclick = () => { alternarFiltro(estadoJG.regiones, tr.dataset.reg); actualizarJG(); });
  tbody.querySelectorAll("tr[data-prov]").forEach((tr) => tr.onclick = () => { alternarFiltro(estadoJG.provincias, tr.dataset.prov); actualizarJG(); });
  tbody.querySelectorAll("tr[data-dist]").forEach((tr) => tr.onclick = () => { alternarFiltro(estadoJG.distritos, tr.dataset.dist); actualizarJG(); });

  const t = d.totales;
  document.getElementById("tabla_jg_pie").innerHTML = `<tr><td class="py-2 px-2">Total (${t.regiones} reg. / ${t.distritos} dist.)</td><td class="py-2 px-2 text-right">${formatearEntero(t.denuncias)}</td><td class="py-2 px-2 text-right">100.0%</td><td class="py-2 px-2 text-right">${formatearDecimal(t.prom_mensual, 1)}</td></tr>`;
}

async function actualizarJG() {
  renderizarChipsActivos("chips_jg", [
    { etiqueta: "Año", lista: estadoJG.anios, extra: syncJG },
    { etiqueta: "Región", lista: estadoJG.regiones },
    { etiqueta: "Provincia", lista: estadoJG.provincias },
    { etiqueta: "Distrito", lista: estadoJG.distritos },
    { etiqueta: "Modalidad", lista: estadoJG.modalidades, extra: syncJG }
  ], actualizarJG, limpiarJG);

  const d = await consultarApi("/api/jerarquia-geografica", { anios: estadoJG.anios, regiones: estadoJG.regiones, provincias: estadoJG.provincias, distritos: estadoJG.distritos, modalidades: estadoJG.modalidades });
  estadoJG.datos = d;
  if (estadoJG.expReg.size === 0 && d.matriz.length > 0) estadoJG.expReg.add(d.matriz[0].region);
  renderMatrizJG();
  sincronizarPaleta();

  const gTree = obtenerGrafico("graf_jg_tree");
  gTree.setOption({
    color: PALETA_SIDPOL,
    tooltip: { formatter: (p) => `${p.name}: <b>${formatearEntero(p.value)}</b> denuncias` },
    series: [{ type: "treemap", roam: false, breadcrumb: { show: false }, data: d.treemap_regiones }]
  });
  conectarClickGrafico(gTree, (p) => { alternarFiltro(estadoJG.regiones, p.name); actualizarJG(); });

  const gDist = obtenerGrafico("graf_jg_dist");
  gDist.setOption({
    color: [PALETA_SIDPOL[0]], tooltip: { trigger: "axis" },
    grid: { left: 8, right: 18, top: 10, bottom: 10, containLabel: true },
    xAxis: { type: "value" },
    yAxis: { type: "category", data: d.top_distritos.categorias, axisLabel: { fontSize: 9 } },
    series: [{ type: "bar", data: d.top_distritos.valores, itemStyle: { borderRadius: [0, 5, 5, 0] } }]
  });
  conectarClickGrafico(gDist, (p) => {
    const dNom = d.top_distritos.nombres_dist[p.dataIndex];
    if (dNom) { alternarFiltro(estadoJG.distritos, dNom); actualizarJG(); }
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  opcJG = await consultarApi("/api/filtros");
  renderizarSelectMultiple("f_jg_anio", opcJG.anios.map(String), "Todos los años");
  renderizarBotonesFiltro("f_jg_mod", opcJG.modalidades, estadoJG.modalidades, actualizarJG);
  document.getElementById("f_jg_anio").onchange = (e) => { estadoJG.anios.length = 0; if (e.target.value) estadoJG.anios.push(e.target.value); actualizarJG(); };
  document.getElementById("btn_exp_jg").onclick = () => { if (estadoJG.datos) { estadoJG.datos.matriz.slice(0, 8).forEach((r) => estadoJG.expReg.add(r.region)); renderMatrizJG(); } };
  document.getElementById("btn_con_jg").onclick = () => { estadoJG.expReg.clear(); estadoJG.expProv.clear(); renderMatrizJG(); };
  document.getElementById("btn_limpiar_jg").onclick = limpiarJG;
  aplicarFiltrosPdfEnObjeto(estadoJG, ["anios", "regiones", "provincias", "distritos", "modalidades"]);
  syncJG();
  document.addEventListener("cambioTema", actualizarJG);
  await actualizarJG();
});
registrarExportador(() => ({ vista: "jerarquia_geografica", filtros: { anios: estadoJG.anios, regiones: estadoJG.regiones, provincias: estadoJG.provincias, distritos: estadoJG.distritos, modalidades: estadoJG.modalidades } }));