const estadoAT = { anios: [], regiones: [], provincias: [], modalidades: [] };
let opcAT = null, mapaAT = null, capaAT = null;

function syncAT() {
  document.getElementById("f_at_anio").value = estadoAT.anios[0] || "";
  document.getElementById("f_at_region").value = estadoAT.regiones[0] || "";
  if (opcAT) renderizarBotonesFiltro("f_at_mod", opcAT.modalidades, estadoAT.modalidades, actualizarAT);
}

function limpiarAT() {
  estadoAT.anios.length = 0; estadoAT.regiones.length = 0; estadoAT.provincias.length = 0; estadoAT.modalidades.length = 0;
  syncAT(); actualizarAT();
}

function iniciarMapaAT() {
  if (!mapaAT) {
    mapaAT = L.map("mapa_at").setView([-9.5, -75.0], 5);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "OpenStreetMap" }).addTo(mapaAT);
    capaAT = L.layerGroup().addTo(mapaAT);
  }
}

async function actualizarAT() {
  renderizarChipsActivos("chips_at", [
    { etiqueta: "Año", lista: estadoAT.anios, extra: syncAT },
    { etiqueta: "Región", lista: estadoAT.regiones, extra: syncAT },
    { etiqueta: "Provincia", lista: estadoAT.provincias },
    { etiqueta: "Modalidad", lista: estadoAT.modalidades, extra: syncAT }
  ], actualizarAT, limpiarAT);

  const d = await consultarApi("/api/analisis-territorial", estadoAT);
  const k = d.kpis;
  document.getElementById("kpi_at_den").textContent = formatearEntero(k.total_denuncias);
  document.getElementById("kpi_at_reg").textContent = k.regiones_activas;
  document.getElementById("kpi_at_prov").textContent = k.provincias_activas;
  document.getElementById("kpi_at_dist").textContent = formatearEntero(k.distritos_activos);
  document.getElementById("kpi_at_top3").textContent = formatearPct(k.top3_concentracion, 1);

  document.getElementById("tabla_at_reg").innerHTML = d.regiones.map((r) => {
    const act = estadoAT.regiones.includes(r.region);
    return `<tr data-reg="${r.region}" class="cursor-pointer ${act ? "bg-emerald-50 dark:bg-emerald-500/20 ring-1 ring-inset ring-emerald-500 font-semibold" : "hover:bg-neutral-50 dark:hover:bg-neutral-800/60"}">
      <td class="py-1.5 px-2">${r.region}</td>
      <td class="py-1.5 px-2 text-right">${formatearEntero(r.denuncias)}</td>
      <td class="py-1.5 px-2 text-right">${formatearPct(r.participacion, 1)}</td>
      <td class="py-1.5 px-2 text-neutral-500">${r.modalidad_top}</td>
    </tr>`;
  }).join("");
  document.querySelectorAll("#tabla_at_reg tr[data-reg]").forEach((tr) => {
    tr.onclick = () => { alternarFiltro(estadoAT.regiones, tr.dataset.reg); syncAT(); actualizarAT(); };
  });

  iniciarMapaAT();
  capaAT.clearLayers();
  const maxD = Math.max(1, ...(d.mapa_puntos.map((p) => p.denuncias)));
  const marcadores = [];
  const borde = esTemaOscuro() ? "#f5f5f5" : "#1E5B34";
  d.mapa_puntos.forEach((p) => {
    const act = estadoAT.regiones.includes(p.region);
    const radio = Math.max(6, Math.min(28, Math.sqrt(p.denuncias / maxD) * 28));
    const c = L.circleMarker([p.lat, p.lon], {
      radius: radio, color: borde, fillColor: act ? "#1E5B34" : "#E5A912", fillOpacity: act ? 0.95 : 0.78, weight: act ? 3 : 1.5
    }).bindTooltip(`<b>${p.region}</b><br/>Denuncias: ${formatearEntero(p.denuncias)} (${p.participacion}%)<br/>Predomina: ${p.modalidad_top}`);
    c.on("click", () => { alternarFiltro(estadoAT.regiones, p.region); syncAT(); actualizarAT(); });
    c.addTo(capaAT);
    marcadores.push(c);
  });
  if (estadoAT.regiones.length > 0 && marcadores.length > 0) {
    mapaAT.fitBounds(L.featureGroup(marcadores).getBounds(), { padding: [30, 30], maxZoom: 7 });
  } else {
    mapaAT.setView([-9.5, -75.0], 5);
  }
  setTimeout(() => mapaAT && mapaAT.invalidateSize(), 150);

  sincronizarPaleta();
  const gProv = obtenerGrafico("graf_at_prov");
  gProv.setOption({
    color: [PALETA_SIDPOL[0]], tooltip: { trigger: "axis" },
    grid: { left: 10, right: 20, top: 10, bottom: 10, containLabel: true },
    xAxis: { type: "value" },
    yAxis: { type: "category", data: d.top_provincias.categorias, axisLabel: { fontSize: 10 } },
    series: [{ type: "bar", data: d.top_provincias.valores, itemStyle: { borderRadius: [0, 6, 6, 0] } }]
  });
  conectarClickGrafico(gProv, (p) => {
    const provNom = d.top_provincias.nombres_prov[p.dataIndex];
    if (provNom) { alternarFiltro(estadoAT.provincias, provNom); actualizarAT(); }
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  opcAT = await consultarApi("/api/filtros");
  renderizarSelectMultiple("f_at_anio", opcAT.anios.map(String), "Todos los años");
  renderizarSelectMultiple("f_at_region", opcAT.regiones, "Todas las regiones");
  renderizarBotonesFiltro("f_at_mod", opcAT.modalidades, estadoAT.modalidades, actualizarAT);
  document.getElementById("f_at_anio").onchange = (e) => { estadoAT.anios.length = 0; if (e.target.value) estadoAT.anios.push(e.target.value); actualizarAT(); };
  document.getElementById("f_at_region").onchange = (e) => { estadoAT.regiones.length = 0; if (e.target.value) estadoAT.regiones.push(e.target.value); actualizarAT(); };
  document.getElementById("btn_limpiar_at").onclick = limpiarAT;
  aplicarFiltrosPdfEnObjeto(estadoAT, ["anios", "regiones", "provincias", "modalidades"]);
  syncAT();
  document.addEventListener("cambioTema", actualizarAT);
  await actualizarAT();
});
registrarExportador(() => ({ vista: "analisis_territorial", filtros: estadoAT }));