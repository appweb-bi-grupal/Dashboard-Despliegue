const estadoMD = { anios: [], regiones: [] };
const COLOR_MOD = {
  "Violencia familiar": "#1E5B34",
  "Hurto": "#E5A912",
  "Robo": "#C8102E",
  "Estafa": "#257DE0",
  "Extorsión": "#9A6A2F",
  "Secuestro": "#0D9488",
  "Otros": "#94a3b8"
};

function syncMD() {
  document.getElementById("f_md_anio").value = estadoMD.anios[0] || "";
  document.getElementById("f_md_region").value = estadoMD.regiones[0] || "";
}
function limpiarMD() { estadoMD.anios.length = 0; estadoMD.regiones.length = 0; syncMD(); actualizarMD(); }

async function actualizarMD() {
  renderizarChipsActivos("chips_md", [
    { etiqueta: "Año", lista: estadoMD.anios, extra: syncMD },
    { etiqueta: "Región", lista: estadoMD.regiones, extra: syncMD }
  ], actualizarMD, limpiarMD);

  const d = await consultarApi("/api/modalidades-delitos", estadoMD);
  sincronizarPaleta();

  const gAp = obtenerGrafico("graf_md_apilado");
  gAp.setOption({
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
    legend: { bottom: 0, textStyle: { fontSize: 10 } },
    grid: { left: 10, right: 12, top: 15, bottom: 42, containLabel: true },
    xAxis: { type: "category", data: d.apilado_anual.anios },
    yAxis: { type: "value", max: 100, axisLabel: { formatter: "{value}%" } },
    series: d.apilado_anual.series.map((s) => ({
      name: s.name, type: "bar", stack: "total",
      itemStyle: { color: COLOR_MOD[s.name] || "#64748B" },
      data: s.data
    }))
  });
  conectarClickGrafico(gAp, (p) => { alternarFiltro(estadoMD.anios, p.name); syncMD(); actualizarMD(); });

  const gEx = obtenerGrafico("graf_md_ext");
  gEx.setOption({
    color: ["#C8102E"], tooltip: { trigger: "axis" },
    grid: { left: 8, right: 20, top: 10, bottom: 10, containLabel: true },
    xAxis: { type: "value" },
    yAxis: { type: "category", data: d.extorsion_regiones.categorias, axisLabel: { fontSize: 9 } },
    series: [{ name: "Extorsión", type: "bar", data: d.extorsion_regiones.valores, itemStyle: { borderRadius: [0, 6, 6, 0] } }]
  });
  conectarClickGrafico(gEx, (p) => { alternarFiltro(estadoMD.regiones, p.name); syncMD(); actualizarMD(); });

  obtenerGrafico("graf_md_heatmap").setOption({
    tooltip: { position: "top", formatter: (p) => `${d.heatmap_region_mod.y[p.value[1]]}<br/>${d.heatmap_region_mod.x[p.value[0]]}: <b>${p.value[2]}%</b>` },
    grid: { left: 12, right: 20, top: 64, bottom: 16, containLabel: true },
    xAxis: { type: "category", data: d.heatmap_region_mod.x, position: "top", axisLabel: { fontSize: 10, rotate: 20 } },
    yAxis: { type: "category", data: d.heatmap_region_mod.y, axisLabel: { fontSize: 9 } },
    visualMap: { min: 0, max: 50, show: false, inRange: { color: ["#FCEFC2", "#E5A912", "#1E5B34"] } },
    series: [{
      type: "heatmap",
      data: d.heatmap_region_mod.data.map((pt) => ({
        value: pt,
        label: { show: true, fontSize: 9, formatter: () => `${pt[2]}%`, color: pt[2] >= 40 ? "#ffffff" : "#1f2937" }
      }))
    }]
  });

  document.getElementById("tabla_md").innerHTML = d.tabla_comparativa.map((r) => `
    <tr>
      <td class="py-2 px-2 font-medium">${r.modalidad}</td>
      <td class="py-2 px-2 text-right">${formatearEntero(r.total)}</td>
      <td class="py-2 px-2 text-right font-semibold">${formatearPct(r.participacion, 1)}</td>
      <td class="py-2 px-2 text-right">${formatearEntero(r.y2018)}</td>
      <td class="py-2 px-2 text-right">${formatearEntero(r.y2023)}</td>
      <td class="py-2 px-2 text-right">${formatearEntero(r.y2025)}</td>
    </tr>
  `).join("");
}

document.addEventListener("DOMContentLoaded", async () => {
  const opc = await consultarApi("/api/filtros");
  renderizarSelectMultiple("f_md_anio", opc.anios.map(String), "Todos los años");
  renderizarSelectMultiple("f_md_region", opc.regiones, "Todas las regiones");
  document.getElementById("f_md_anio").onchange = (e) => { estadoMD.anios.length = 0; if (e.target.value) estadoMD.anios.push(e.target.value); actualizarMD(); };
  document.getElementById("f_md_region").onchange = (e) => { estadoMD.regiones.length = 0; if (e.target.value) estadoMD.regiones.push(e.target.value); actualizarMD(); };
  document.getElementById("btn_limpiar_md").onclick = limpiarMD;
  aplicarFiltrosPdfEnObjeto(estadoMD, ["anios", "regiones"]);
  syncMD();
  document.addEventListener("cambioTema", actualizarMD);
  await actualizarMD();
});
registrarExportador(() => ({ vista: "modalidades_delitos", filtros: estadoMD }));