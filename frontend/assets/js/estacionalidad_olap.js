const estadoOL = { anios: [], regiones: [], modalidades: [] };
let opcOL = null;

function syncOL() {
  document.getElementById('f_ol_anio').value = estadoOL.anios[0] || '';
  document.getElementById('f_ol_region').value = estadoOL.regiones[0] || '';
  if (opcOL)
    renderizarBotonesFiltro('f_ol_mod', opcOL.modalidades, estadoOL.modalidades, actualizarOL);
}
function limpiarOL() {
  estadoOL.anios.length = 0;
  estadoOL.regiones.length = 0;
  estadoOL.modalidades.length = 0;
  syncOL();
  actualizarOL();
}

async function actualizarOL() {
  renderizarChipsActivos(
    'chips_ol',
    [
      { etiqueta: 'Año', lista: estadoOL.anios, extra: syncOL },
      { etiqueta: 'Región', lista: estadoOL.regiones, extra: syncOL },
      { etiqueta: 'Modalidad', lista: estadoOL.modalidades, extra: syncOL },
    ],
    actualizarOL,
    limpiarOL
  );

  const d = await consultarApi('/api/estacionalidad-olap', estadoOL);
  sincronizarPaleta();

  obtenerGrafico('graf_ol_estac').setOption({
    tooltip: {
      position: 'top',
      formatter: (p) =>
        `${d.estacionalidad.y[p.value[1]]} - ${d.estacionalidad.x[p.value[0]]}: <b>${p.value[2]}</b>`,
    },
    grid: { left: 10, right: 16, top: 15, bottom: 20, containLabel: true },
    xAxis: { type: 'category', data: d.estacionalidad.x },
    yAxis: { type: 'category', data: d.estacionalidad.y, axisLabel: { fontSize: 10 } },
    visualMap: {
      min: 75,
      max: 125,
      show: false,
      inRange: { color: ['#1E5B34', '#F8F5EA', '#C8102E'] },
    },
    series: [
      {
        type: 'heatmap',
        data: d.estacionalidad.data.map((pt) => ({
          value: pt,
          label: {
            show: true,
            fontSize: 10,
            formatter: () => String(pt[2]),
            color: pt[2] >= 112 || pt[2] <= 87 ? '#ffffff' : '#1f2937',
          },
        })),
      },
    ],
  });

  obtenerGrafico('graf_ol_rollup').setOption({
    color: [PALETA_SIDPOL[0]],
    tooltip: { trigger: 'axis' },
    grid: { left: 10, right: 18, top: 10, bottom: 10, containLabel: true },
    xAxis: { type: 'value' },
    yAxis: { type: 'category', data: d.olap_rollup_depto.categorias, axisLabel: { fontSize: 10 } },
    series: [
      { type: 'bar', data: d.olap_rollup_depto.valores, itemStyle: { borderRadius: [0, 5, 5, 0] } },
    ],
  });

  const drill = d.olap_drill_trimestre_mes || [];
  const coloresTrim = { T1: PALETA_SIDPOL[0], T2: '#E5A912', T3: '#257DE0', T4: '#C8102E' };
  obtenerGrafico('graf_ol_drill').setOption({
    tooltip: {
      trigger: 'axis',
      formatter: (ps) => {
        const it = drill[ps[0].dataIndex];
        return `${it.trimestre} - ${it.mes}: <b>${formatearEntero(it.denuncias)}</b>`;
      },
    },
    grid: { left: 10, right: 16, top: 16, bottom: 10, containLabel: true },
    xAxis: {
      type: 'category',
      data: drill.map((x) => `${x.trimestre}·${x.mes}`),
      axisLabel: { fontSize: 10, rotate: 30 },
    },
    yAxis: { type: 'value' },
    series: [
      {
        type: 'bar',
        data: drill.map((x) => ({
          value: x.denuncias,
          itemStyle: {
            color: coloresTrim[x.trimestre] || PALETA_SIDPOL[0],
            borderRadius: [5, 5, 0, 0],
          },
        })),
      },
    ],
  });

  const piv = d.olap_pivot;
  document.getElementById('thead_ol_pivot').innerHTML =
    `<tr><th class="py-2 px-2">Modalidad</th>${piv.anios.map((a) => `<th class="py-2 px-2 text-right">${a}</th>`).join('')}<th class="py-2 px-2 text-right">Total</th></tr>`;
  document.getElementById('tbody_ol_pivot').innerHTML = piv.filas
    .map(
      (f) =>
        `<tr><td class="py-2 px-2 font-medium">${f.modalidad}</td>${piv.anios.map((a) => `<td class="py-2 px-2 text-right">${formatearEntero(f.valores[a])}</td>`).join('')}<td class="py-2 px-2 text-right font-semibold">${formatearEntero(f.total)}</td></tr>`
    )
    .join('');
  document.getElementById('tfoot_ol_pivot').innerHTML =
    `<tr><td class="py-2.5 px-2">Total</td>${piv.anios.map((a) => `<td class="py-2.5 px-2 text-right">${formatearEntero(piv.totales_col[a])}</td>`).join('')}<td class="py-2.5 px-2 text-right">${formatearEntero(piv.gran_total)}</td></tr>`;
}

document.addEventListener('DOMContentLoaded', async () => {
  opcOL = await consultarApi('/api/filtros');
  renderizarSelectMultiple('f_ol_anio', opcOL.anios.map(String), 'Todos los años');
  renderizarSelectMultiple('f_ol_region', opcOL.regiones, 'Todas las regiones');
  renderizarBotonesFiltro('f_ol_mod', opcOL.modalidades, estadoOL.modalidades, actualizarOL);
  document.getElementById('f_ol_anio').onchange = (e) => {
    estadoOL.anios.length = 0;
    if (e.target.value) estadoOL.anios.push(e.target.value);
    actualizarOL();
  };
  document.getElementById('f_ol_region').onchange = (e) => {
    estadoOL.regiones.length = 0;
    if (e.target.value) estadoOL.regiones.push(e.target.value);
    actualizarOL();
  };
  document.getElementById('btn_limpiar_ol').onclick = limpiarOL;
  aplicarFiltrosPdfEnObjeto(estadoOL, ['anios', 'regiones', 'modalidades']);
  syncOL();
  document.addEventListener('cambioTema', actualizarOL);
  await actualizarOL();
});
registrarExportador(() => ({ vista: 'estacionalidad_olap', filtros: estadoOL }));
