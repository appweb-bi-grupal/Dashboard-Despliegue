function limpiarAN() {
  document.getElementById("f_an_reg").value = "";
  document.getElementById("f_an_mod").value = "";
  document.getElementById("f_an_tipo").value = "TODOS";
  actualizarAN();
}

async function actualizarAN() {
  const reg = document.getElementById("f_an_reg").value;
  const mod = document.getElementById("f_an_mod").value;
  const tipo = document.getElementById("f_an_tipo").value;

  const lstReg = reg ? [reg] : [];
  const lstMod = mod ? [mod] : [];
  const lstTip = tipo && tipo !== "TODOS" ? [tipo] : [];
  renderizarChipsActivos("chips_an", [
    { etiqueta: "Región", lista: lstReg, extra: () => { document.getElementById("f_an_reg").value = ""; } },
    { etiqueta: "Modalidad", lista: lstMod, extra: () => { document.getElementById("f_an_mod").value = ""; } },
    { etiqueta: "Tipo", lista: lstTip, extra: () => { document.getElementById("f_an_tipo").value = "TODOS"; } }
  ], actualizarAN, limpiarAN);

  const d = await consultarApi("/api/ml/anomalias", {
    region: reg || "TODAS",
    modalidad: mod || "TODAS",
    tipo: tipo || "TODOS"
  });
  const c = d.conteos;
  document.getElementById("k_an_cons").textContent = c.Consenso_3_de_4;
  document.getElementById("k_an_mad").textContent = c.MAD_Robusto;
  document.getElementById("k_an_if").textContent = c.IsolationForest;
  document.getElementById("k_an_lof").textContent = c.LOF;
  document.getElementById("k_an_svm").textContent = c.OneClassSVM;

  sincronizarPaleta();
  obtenerGrafico("graf_an_mes").setOption({
    color: ["#C8102E"], tooltip: { trigger: "axis" },
    grid: { left: 10, right: 14, top: 16, bottom: 10, containLabel: true },
    xAxis: { type: "category", data: d.por_mes.categorias, axisLabel: { fontSize: 10, rotate: 35 } },
    yAxis: { type: "value" },
    series: [{ name: "Eventos", type: "bar", data: d.por_mes.valores }]
  });

  document.getElementById("tbody_an").innerHTML = d.eventos.map((e) => `
    <tr>
      <td class="py-1.5 px-2 font-mono">${e.fecha}</td>
      <td class="py-1.5 px-2 font-medium">${e.region}</td>
      <td class="py-1.5 px-2">${e.modalidad}</td>
      <td class="py-1.5 px-2 text-right font-semibold">${formatearEntero(e.cantidad)}</td>
      <td class="py-1.5 px-2 text-right text-neutral-500">${formatearDecimal(e.media_12m, 1)}</td>
      <td class="py-1.5 px-2 text-right font-mono ${e.z_local > 0 ? "text-red-600" : "text-amber-600"}">${e.z_local}</td>
      <td class="py-1.5 px-2"><span class="px-2 py-0.5 rounded-full text-[10px] font-semibold ${e.tipo === "Pico al alza" ? "bg-red-100 text-red-700" : "bg-amber-100 text-amber-700"}">${e.tipo}</span></td>
      <td class="py-1.5 px-2 text-center font-bold">${e.votos}/4</td>
    </tr>
  `).join("");
}

document.addEventListener("DOMContentLoaded", async () => {
  const opc = await consultarApi("/api/filtros");
  renderizarSelectMultiple("f_an_reg", opc.regiones, "Todas las regiones");
  renderizarSelectMultiple("f_an_mod", opc.modalidades, "Todas las modalidades");
  document.getElementById("f_an_reg").onchange = actualizarAN;
  document.getElementById("f_an_mod").onchange = actualizarAN;
  document.getElementById("f_an_tipo").onchange = actualizarAN;
  document.getElementById("btn_limpiar_an").onclick = limpiarAN;
  if (window.__PDF_CONFIG__ && window.__PDF_CONFIG__.filtros) {
    const f = window.__PDF_CONFIG__.filtros;
    if (f.region && f.region !== "TODAS") document.getElementById("f_an_reg").value = f.region;
    if (f.modalidad && f.modalidad !== "TODAS") document.getElementById("f_an_mod").value = f.modalidad;
    if (f.tipo) document.getElementById("f_an_tipo").value = f.tipo;
  }
  document.addEventListener("cambioTema", actualizarAN);
  await actualizarAN();
});
registrarExportador(() => ({ vista: "anomalias_tendencias", filtros: { region: document.getElementById("f_an_reg")?.value || "TODAS", modalidad: document.getElementById("f_an_mod")?.value || "TODAS", tipo: document.getElementById("f_an_tipo")?.value || "TODOS" } }));