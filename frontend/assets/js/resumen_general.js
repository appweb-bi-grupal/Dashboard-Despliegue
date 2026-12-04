const estadoRG = { anios: [], regiones: [], grupos: [], modalidades: [] };
let opcRG = null;

function syncRG() {
  document.getElementById("f_rg_anio").value = estadoRG.anios[0] || "";
  document.getElementById("f_rg_region").value = estadoRG.regiones[0] || "";
  document.getElementById("f_rg_grupo").value = estadoRG.grupos[0] || "";
  if (opcRG) renderizarBotonesFiltro("f_rg_mod", opcRG.modalidades, estadoRG.modalidades, actualizarRG);
}

function limpiarRG() {
  estadoRG.anios.length = 0; estadoRG.regiones.length = 0; estadoRG.grupos.length = 0; estadoRG.modalidades.length = 0;
  syncRG(); actualizarRG();
}

async function actualizarRG() {
  renderizarChipsActivos("chips_rg", [
    { etiqueta: "Año", lista: estadoRG.anios, extra: syncRG },
    { etiqueta: "Región", lista: estadoRG.regiones, extra: syncRG },
    { etiqueta: "Grupo", lista: estadoRG.grupos, extra: syncRG },
    { etiqueta: "Modalidad", lista: estadoRG.modalidades, extra: syncRG }
  ], actualizarRG, limpiarRG);

  const d = await consultarApi("/api/resumen-general", estadoRG);
  const k = d.kpis;
  document.getElementById("kpi_rg_total").textContent = formatearEntero(k.total_denuncias);
  document.getElementById("kpi_rg_prom").textContent = formatearEntero(Math.round(k.promedio_mensual));
  document.getElementById("kpi_rg_var_tit").textContent = `Var. ${k.ult_anio} vs ${k.ult_anio - 1} (${k.meses_ult_anio}m)`;
  document.getElementById("kpi_rg_var").textContent = (k.var_ult_pct > 0 ? "+" : "") + formatearPct(k.var_ult_pct);
  document.getElementById("kpi_rg_meses").textContent = formatearEntero(k.meses_datos);
  document.getElementById("kpi_rg_mod").textContent = k.modalidad_principal;
  document.getElementById("kpi_rg_reg").textContent = k.region_principal;
  sincronizarPaleta();

  const gAn = obtenerGrafico("graf_rg_anual");
  gAn.setOption({
    tooltip: { trigger: "axis" },
    grid: { left: 10, right: 10, top: 24, bottom: 10, containLabel: true },
    xAxis: { type: "category", data: d.por_anio.categorias },
    yAxis: { type: "value" },
    series: [{
      type: "bar", barMaxWidth: 42,
      data: d.por_anio.valores.map((v, i) => ({ value: v, itemStyle: { color: d.por_anio.completos[i] ? PALETA_SIDPOL[0] : "#6FAE5B", borderRadius: [6, 6, 0, 0] } }))
    }]
  });
  conectarClickGrafico(gAn, (p) => { alternarFiltro(estadoRG.anios, p.name); syncRG(); actualizarRG(); });

  const gGr = obtenerGrafico("graf_rg_grupos");
  gGr.setOption({
    color: PALETA_SIDPOL, tooltip: { trigger: "item", formatter: "{b}: {c} ({d}%)" },
    legend: { bottom: 0, textStyle: { fontSize: 10 } },
    series: [{ type: "pie", radius: ["44%", "70%"], center: ["50%", "40%"], label: { show: false }, data: d.por_grupo }]
  });
  conectarClickGrafico(gGr, (p) => { alternarFiltro(estadoRG.grupos, p.name); syncRG(); actualizarRG(); });

  const gMod = obtenerGrafico("graf_rg_mods");
  gMod.setOption({
    color: [PALETA_SIDPOL[0]], tooltip: { trigger: "axis" },
    grid: { left: 8, right: 18, top: 10, bottom: 10, containLabel: true },
    xAxis: { type: "value" },
    yAxis: { type: "category", data: d.por_modalidad.categorias, axisLabel: { fontSize: 10, width: 110, overflow: "truncate" } },
    series: [{ type: "bar", data: d.por_modalidad.valores, itemStyle: { borderRadius: [0, 6, 6, 0] } }]
  });
  conectarClickGrafico(gMod, (p) => { alternarFiltro(estadoRG.modalidades, p.name); syncRG(); actualizarRG(); });

  const gReg = obtenerGrafico("graf_rg_regiones");
  gReg.setOption({
    color: [PALETA_SIDPOL[1]], tooltip: { trigger: "axis" },
    grid: { left: 8, right: 18, top: 10, bottom: 10, containLabel: true },
    xAxis: { type: "value" },
    yAxis: { type: "category", data: d.top_regiones.categorias, axisLabel: { fontSize: 9, width: 120, overflow: "truncate" } },
    series: [{ type: "bar", data: d.top_regiones.valores, itemStyle: { borderRadius: [0, 6, 6, 0] } }]
  });
  conectarClickGrafico(gReg, (p) => { alternarFiltro(estadoRG.regiones, p.name); syncRG(); actualizarRG(); });

  const gMes = obtenerGrafico("graf_rg_mensual");
  gMes.setOption({
    color: [PALETA_SIDPOL[0]], tooltip: { trigger: "axis" },
    grid: { left: 10, right: 16, top: 18, bottom: 10, containLabel: true },
    xAxis: { type: "category", data: d.por_mes.categorias, axisLabel: { fontSize: 10 } },
    yAxis: { type: "value" },
    series: [{ name: "Denuncias", type: "line", smooth: true, areaStyle: { opacity: 0.14 }, data: d.por_mes.valores }]
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  opcRG = await consultarApi("/api/filtros");
  renderizarSelectMultiple("f_rg_anio", opcRG.anios.map(String), "Todos los años");
  renderizarSelectMultiple("f_rg_region", opcRG.regiones, "Todas las regiones");
  renderizarSelectMultiple("f_rg_grupo", opcRG.grupos, "Todos los grupos");
  renderizarBotonesFiltro("f_rg_mod", opcRG.modalidades, estadoRG.modalidades, actualizarRG);

  const bindSel = (id, lst) => document.getElementById(id).addEventListener("change", (e) => { lst.length = 0; if (e.target.value) lst.push(e.target.value); actualizarRG(); });
  bindSel("f_rg_anio", estadoRG.anios); bindSel("f_rg_region", estadoRG.regiones); bindSel("f_rg_grupo", estadoRG.grupos);
  document.getElementById("btn_limpiar_rg").onclick = limpiarRG;
  aplicarFiltrosPdfEnObjeto(estadoRG, ["anios", "regiones", "grupos", "modalidades"]);
  syncRG();
  document.addEventListener("cambioTema", actualizarRG);
  await actualizarRG();
});
registrarExportador(() => ({ vista: "resumen_general", filtros: estadoRG }));