const estadoDX = { modalidades: [], regiones: [], exp: new Set(), datos: null };
let opcDX = null;

function syncDX() {
  if (opcDX)
    renderizarBotonesFiltro('f_dx_mod', opcDX.modalidades, estadoDX.modalidades, actualizarDX);
}
function limpiarDX() {
  estadoDX.modalidades.length = 0;
  estadoDX.regiones.length = 0;
  syncDX();
  actualizarDX();
}

function renderMatrizDX() {
  const d = estadoDX.datos;
  if (!d) return;
  let html = '';
  d.matriz.forEach((m) => {
    const ab = estadoDX.exp.has(m.region);
    const act = estadoDX.regiones.includes(m.region);
    const cls = act
      ? 'bg-emerald-100/80 dark:bg-emerald-500/25 ring-1 ring-inset ring-emerald-600 font-semibold cursor-pointer'
      : 'bg-neutral-50 dark:bg-neutral-800/60 hover:bg-neutral-100 dark:hover:bg-neutral-800 font-semibold cursor-pointer';
    html += `<tr data-reg="${m.region}" class="${cls}">
      <td class="py-1.5 px-1.5"><button type="button" data-er="${m.region}" class="w-4 h-4 mr-1 rounded border border-neutral-300 dark:border-neutral-600 text-[10px]">${ab ? '-' : '+'}</button>${m.region}</td>
      <td class="py-1.5 px-1.5 text-right">${formatearEntero(m.denuncias)}</td>
      <td class="py-1.5 px-1.5 text-right">${formatearEntero(m.primer_anio)}</td>
      <td class="py-1.5 px-1.5 text-right text-emerald-700 dark:text-emerald-400">${formatearEntero(m.ultimo_anio)}</td>
    </tr>`;
    if (ab) {
      m.items.forEach((it) => {
        html += `<tr class="text-[11px] text-neutral-600 dark:text-neutral-400">
          <td class="py-1 px-1.5 pl-6 font-mono">${it.ubigeo} - ${it.distrito}</td>
          <td class="py-1 px-1.5 text-right">${formatearEntero(it.denuncias)}</td>
          <td class="py-1 px-1.5 text-right">${formatearEntero(it.primer_anio)}</td>
          <td class="py-1 px-1.5 text-right">${formatearEntero(it.ultimo_anio)}</td>
        </tr>`;
      });
    }
  });
  const tb = document.getElementById('tbody_dx');
  tb.innerHTML = html;
  tb.querySelectorAll('button[data-er]').forEach(
    (b) =>
      (b.onclick = (e) => {
        e.stopPropagation();
        const v = b.dataset.er;
        estadoDX.exp.has(v) ? estadoDX.exp.delete(v) : estadoDX.exp.add(v);
        renderMatrizDX();
      })
  );
  tb.querySelectorAll('tr[data-reg]').forEach(
    (tr) =>
      (tr.onclick = () => {
        alternarFiltro(estadoDX.regiones, tr.dataset.reg);
        actualizarDX();
      })
  );
}

async function actualizarDX() {
  renderizarChipsActivos(
    'chips_dx',
    [
      { etiqueta: 'Modalidad', lista: estadoDX.modalidades, extra: syncDX },
      { etiqueta: 'Región', lista: estadoDX.regiones },
    ],
    actualizarDX,
    limpiarDX
  );

  const d = await consultarApi('/api/dax-indicadores', {
    modalidades: estadoDX.modalidades,
    regiones: estadoDX.regiones,
  });
  estadoDX.datos = d;
  const k = d.kpis;
  document.getElementById('k_dx_rows').textContent = formatearEntero(k.countrows);
  document.getElementById('k_dx_foco').textContent = formatearEntero(k.foco_alto);
  document.getElementById('k_dx_fmt').textContent = k.total_formateado;
  document.getElementById('th_dx_p').textContent = `Año ${k.anio_min}`;
  document.getElementById('th_dx_u').textContent = `Año ${k.anio_ult_comp}`;

  sincronizarPaleta();
  obtenerGrafico('graf_dx_and').setOption({
    color: PALETA_SIDPOL,
    tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
    legend: { bottom: 0, textStyle: { fontSize: 10 } },
    series: [
      {
        type: 'pie',
        radius: ['44%', '70%'],
        center: ['50%', '40%'],
        label: { show: false },
        data: d.logica_and,
      },
    ],
  });
  const catsOr = d.logica_or.categorias.map((c) =>
    c.startsWith('Alto Impacto') ? 'Alto Impacto (||)' : c
  );
  obtenerGrafico('graf_dx_or').setOption({
    color: ['#C8102E', '#1E5B34'],
    tooltip: {
      trigger: 'axis',
      formatter: (ps) =>
        `${d.logica_or.categorias[ps[0].dataIndex]}: <b>${formatearEntero(ps[0].value)}</b>`,
    },
    grid: { left: 10, right: 20, top: 10, bottom: 10, containLabel: true },
    xAxis: { type: 'value' },
    yAxis: { type: 'category', data: catsOr, axisLabel: { fontSize: 10 } },
    series: [{ type: 'bar', barMaxWidth: 32, data: d.logica_or.valores }],
  });
  renderMatrizDX();
}

document.addEventListener('DOMContentLoaded', async () => {
  opcDX = await consultarApi('/api/filtros');
  renderizarBotonesFiltro('f_dx_mod', opcDX.modalidades, estadoDX.modalidades, actualizarDX);
  document.getElementById('btn_limpiar_dx').onclick = limpiarDX;
  document.getElementById('btn_exp_dx').onclick = () => {
    if (estadoDX.datos) {
      estadoDX.datos.matriz.slice(0, 6).forEach((m) => estadoDX.exp.add(m.region));
      renderMatrizDX();
    }
  };
  document.getElementById('btn_con_dx').onclick = () => {
    estadoDX.exp.clear();
    renderMatrizDX();
  };
  aplicarFiltrosPdfEnObjeto(estadoDX, ['modalidades', 'regiones']);
  syncDX();
  document.addEventListener('cambioTema', actualizarDX);
  await actualizarDX();
});
registrarExportador(() => ({
  vista: 'indicadores_dax_logica',
  filtros: { modalidades: estadoDX.modalidades, regiones: estadoDX.regiones },
}));
