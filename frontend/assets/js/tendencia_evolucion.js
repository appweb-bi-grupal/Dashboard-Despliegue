const estadoTE = { regiones: [], modalidades: [] };
let opcTE = null;

function syncTE() {
  document.getElementById("f_te_region").value = estadoTE.regiones[0] || "";
  if (opcTE) renderizarBotonesFiltro("f_te_mod", opcTE.modalidades, estadoTE.modalidades, actualizarTE);
}

function limpiarTE() { estadoTE.regiones.length = 0; estadoTE.modalidades.length = 0; syncTE(); actualizarTE(); }

async function actualizarTE() {
  renderizarChipsActivos("chips_te", [
    { etiqueta: "Región", lista: estadoTE.regiones, extra: syncTE },
    { etiqueta: "Modalidad", lista: estadoTE.modalidades, extra: syncTE }
  ], actualizarTE, limpiarTE);

  const d = await consultarApi("/api/tendencia-evolucion", estadoTE);
  sincronizarPaleta();

  document.getElementById("tabla_te_anual").innerHTML = d.tabla_anual.map((r) => `
    <tr>
      <td class="py-1.5 px-2 font-semibold">${r.anio}${r.completo ? "" : " *"}</td>
      <td class="py-1.5 px-2 text-right">${formatearEntero(r.denuncias)}</td>
      <td class="py-1.5 px-2 text-right ${r.var_anual > 0 ? "text-red-600" : "text-emerald-600"}">${r.var_anual === null ? "-" : formatearPct(r.var_anual, 1)}</td>
      <td class="py-1.5 px-2 text-right">${formatearEntero(r.ene_jul)}</td>
      <td class="py-1.5 px-2 text-right ${r.var_ene_jul > 0 ? "text-red-600" : "text-emerald-600"}">${r.var_ene_jul === null ? "-" : formatearPct(r.var_ene_jul, 1)}</td>
    </tr>
  `).join("");

  obtenerGrafico("graf_te_curvas").setOption({
    color: PALETA_SIDPOL, tooltip: { trigger: "axis" },
    legend: { top: 0, textStyle: { fontSize: 10 } },
    grid: { left: 10, right: 14, top: 44, bottom: 10, containLabel: true },
    xAxis: { type: "category", data: d.meses_etiquetas },
    yAxis: { type: "value" },
    series: d.curvas_anuales.map((s) => ({ name: s.name, type: "line", smooth: true, data: s.data }))
  });

  obtenerGrafico("graf_te_grupos").setOption({
    color: PALETA_SIDPOL, tooltip: { trigger: "axis" },
    legend: { top: 0, textStyle: { fontSize: 10 } },
    grid: { left: 10, right: 14, top: 44, bottom: 10, containLabel: true },
    xAxis: { type: "category", data: d.evolucion_grupos.categorias },
    yAxis: { type: "value" },
    series: d.evolucion_grupos.series.map((s) => ({ name: s.name, type: "line", stack: "g", areaStyle: { opacity: 0.45 }, data: s.data }))
  });

  obtenerGrafico("graf_te_crec").setOption({
    tooltip: { trigger: "axis" },
    grid: { left: 8, right: 20, top: 10, bottom: 10, containLabel: true },
    xAxis: { type: "value", axisLabel: { formatter: "{value}%" } },
    yAxis: { type: "category", data: d.crecimiento_modalidades.map((x) => x.modalidad), axisLabel: { fontSize: 10 } },
    series: [{
      type: "bar",
      data: d.crecimiento_modalidades.map((x) => ({ value: x.var_pct, itemStyle: { color: x.var_pct >= 0 ? "#C8102E" : "#1E5B34", borderRadius: [0, 5, 5, 0] } }))
    }]
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  opcTE = await consultarApi("/api/filtros");
  renderizarSelectMultiple("f_te_region", opcTE.regiones, "Todas las regiones");
  renderizarBotonesFiltro("f_te_mod", opcTE.modalidades, estadoTE.modalidades, actualizarTE);
  document.getElementById("f_te_region").onchange = (e) => { estadoTE.regiones.length = 0; if (e.target.value) estadoTE.regiones.push(e.target.value); actualizarTE(); };
  document.getElementById("btn_limpiar_te").onclick = limpiarTE;
  aplicarFiltrosPdfEnObjeto(estadoTE, ["regiones", "modalidades"]);
  syncTE();
  document.addEventListener("cambioTema", actualizarTE);
  await actualizarTE();
});
registrarExportador(() => ({ vista: "tendencia_evolucion", filtros: estadoTE }));
