let distritosMeta = [];
let mapaCL = null,
  capaCL = null;
let territorioSeleccionadoCL = null;

function badgeRiesgo(n) {
  if (n === 'Bajo')
    return 'px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800';
  if (n === 'Medio')
    return 'px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-800';
  return 'px-2 py-0.5 rounded-full text-[10px] font-bold bg-red-100 text-red-700';
}

function poblarDistritosPorRegion() {
  const reg = document.getElementById('ml_reg_sim').value;
  const sub = reg ? distritosMeta.filter((x) => x.region === reg) : distritosMeta;
  const sel = document.getElementById('ml_dist_sim');
  sel.innerHTML = sub
    .map((d) => `<option value="${d.ubigeo}">${d.distrito} (${d.provincia})</option>`)
    .join('');
  const lima = sub.find((d) => d.ubigeo === '150101');
  if (lima) sel.value = '150101';
}

async function ejecutarSimuladorML() {
  const prevVal = document.getElementById('ml_prev_sim').value;
  const payload = {
    ubigeo: document.getElementById('ml_dist_sim').value,
    modalidad: document.getElementById('ml_mod_sim').value,
    anio: Number(document.getElementById('ml_anio_sim').value),
    mes: Number(document.getElementById('ml_mes_sim').value),
    denuncias_mes_previo: prevVal !== '' ? Number(prevVal) : null,
  };
  mostrarCargando('Calculando predicción LightGBM...');
  try {
    const r = await apiFetch('/api/ml/predecir-distrito', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const d = await r.json();
    const p = d.predicciones,
      c = d.contexto_historico,
      u = d.ubicacion;
    document.getElementById('res_sim_demanda').textContent = formatearDecimal(
      p.denuncias_estimadas,
      1
    );
    document.getElementById('res_sim_ubic').textContent =
      `${u.distrito} (${u.provincia}) - ${d.parametros.modalidad}`;
    document.getElementById('res_sim_prob').textContent = formatearPct(p.prob_alerta_pico, 1);
    const b = document.getElementById('badge_sim_riesgo');
    b.textContent = p.nivel_riesgo;
    b.className = badgeRiesgo(p.nivel_riesgo);
    document.getElementById('res_sim_umbral').textContent =
      `Umbral pico (+30%): >= ${p.umbral_pico_30}`;
    document.getElementById('ml_prev_sim').placeholder =
      `Real previo: ${c.lag_1_usado} (dejar vacío para usar real)`;
    document.getElementById('res_sim_ctx').innerHTML = `
      <div>Mes previo usado: <b>${c.lag_1_usado}</b></div>
      <div>Promedio 6m: <b>${c.promedio_6m}</b> | 12m: <b>${c.promedio_12m}</b></div>
      <div>Mismo mes año ant.: <b>${c.mismo_mes_anio_ant}</b></div>
      <div>Máximo histórico: <b>${c.max_historico}</b></div>`;

    const cats = c.serie_12m
      .map((x) => x.periodo)
      .concat([`${d.parametros.anio}-${String(d.parametros.mes).padStart(2, '0')} (Pred)`]);
    const valsReal = c.serie_12m.map((x) => x.valor).concat([null]);
    const valsPred = new Array(Math.max(0, c.serie_12m.length - 1))
      .fill(null)
      .concat([c.serie_12m[c.serie_12m.length - 1].valor, p.denuncias_estimadas]);
    obtenerGrafico('graf_sim_hist').setOption({
      color: [PALETA_SIDPOL[0], '#E5A912'],
      tooltip: { trigger: 'axis' },
      grid: { left: 10, right: 14, top: 18, bottom: 10, containLabel: true },
      xAxis: { type: 'category', data: cats, axisLabel: { fontSize: 10 } },
      yAxis: { type: 'value' },
      series: [
        { name: 'Histórico', type: 'line', smooth: true, data: valsReal },
        {
          name: 'Predicción',
          type: 'line',
          lineStyle: { type: 'dashed', width: 3 },
          data: valsPred,
        },
      ],
    });
  } finally {
    ocultarCargando();
  }
}

async function actualizarPronostico() {
  const payload = {
    region: document.getElementById('ml_pron_reg').value || 'TODAS',
    modalidad: document.getElementById('ml_pron_mod').value || 'TODAS',
    horizonte: Number(document.getElementById('ml_pron_h').value || 6),
  };
  const r = await apiFetch('/api/ml/pronostico', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const d = await r.json();
  document.getElementById('lbl_pron_info').textContent =
    `Modelo: ${d.modelo} | Error backtest (MAPE): ${d.mape_backtest}% | Estimado horizonte: ${formatearEntero(d.resumen.pronostico_horizonte_total)}`;

  const hF = d.historico.map((x) => x.fecha),
    pF = d.proyeccion.map((x) => x.fecha);
  const todasF = hF.concat(pF);
  const sReal = d.historico.map((x) => x.valor).concat(new Array(pF.length).fill(null));
  const padH = new Array(Math.max(0, hF.length - 1)).fill(null);
  const ultReal = d.historico.length ? d.historico[d.historico.length - 1].valor : 0;
  const sPron = padH.concat([ultReal]).concat(d.proyeccion.map((x) => x.pronostico));
  const sMin = padH.concat([ultReal]).concat(d.proyeccion.map((x) => x.min95));
  const sMax = padH.concat([ultReal]).concat(d.proyeccion.map((x) => x.max95));

  obtenerGrafico('graf_pron_serie').setOption({
    color: [PALETA_SIDPOL[0], '#E5A912', '#94a3b8', '#94a3b8'],
    tooltip: { trigger: 'axis' },
    legend: { top: 0, textStyle: { fontSize: 10 } },
    grid: { left: 10, right: 16, top: 36, bottom: 10, containLabel: true },
    xAxis: { type: 'category', data: todasF, axisLabel: { fontSize: 10 } },
    yAxis: { type: 'value' },
    series: [
      { name: 'Real', type: 'line', smooth: true, data: sReal },
      { name: 'Pronóstico', type: 'line', lineStyle: { type: 'dashed', width: 3 }, data: sPron },
      {
        name: 'Mín 95%',
        type: 'line',
        lineStyle: { type: 'dotted', width: 1.5 },
        symbol: 'none',
        data: sMin,
      },
      {
        name: 'Máx 95%',
        type: 'line',
        lineStyle: { type: 'dotted', width: 1.5 },
        symbol: 'none',
        data: sMax,
      },
    ],
  });
}

async function seleccionarTerritorioCluster(pt) {
  if (!pt) return;
  if (territorioSeleccionadoCL === pt.territorio) {
    territorioSeleccionadoCL = null;
    document.getElementById('ml_pron_reg').value = '';
  } else {
    territorioSeleccionadoCL = pt.territorio;
    if (pt.region) {
      document.getElementById('ml_pron_reg').value = pt.region;
      document.getElementById('ml_reg_sim').value = pt.region;
      poblarDistritosPorRegion();
      await ejecutarSimuladorML();
    }
  }
  await Promise.all([actualizarClustering(), actualizarPronostico()]);
}

async function actualizarClustering() {
  const nivel = document.getElementById('ml_cl_nivel').value || 'regiones';
  const d = await consultarApi('/api/ml/clustering', { nivel });
  document.getElementById('lbl_cl_info').textContent =
    `K = ${d.k_optimo} | Silueta = ${d.silhouette[String(d.k_optimo)]} | Varianza PCA = ${d.varianza_pca[0]}% + ${d.varianza_pca[1]}%`;

  const cols = ['#1E5B34', '#E5A912', '#C8102E', '#257DE0'];
  const gruposMap = {};
  const bordeSel = esTemaOscuro() ? '#ffffff' : '#000000';
  d.puntos.forEach((pt) => {
    if (!gruposMap[pt.cluster_id])
      gruposMap[pt.cluster_id] = { cid: pt.cluster_id, nombre: pt.perfil, items: [] };
    const activo = !territorioSeleccionadoCL || territorioSeleccionadoCL === pt.territorio;
    const esSel = territorioSeleccionadoCL === pt.territorio;
    gruposMap[pt.cluster_id].items.push({
      name: pt.territorio,
      value: [pt.pc1, pt.pc2, pt.total_denuncias],
      pt,
      itemStyle: {
        color: cols[pt.cluster_id % cols.length],
        opacity: activo ? 0.92 : 0.25,
        borderColor: esSel ? bordeSel : '#ffffff',
        borderWidth: esSel ? 3 : 1,
      },
    });
  });
  const gruposOrdenados = Object.values(gruposMap).sort((a, b) => a.cid - b.cid);

  const gCl = obtenerGrafico('graf_cl_pca');
  gCl.setOption({
    color: gruposOrdenados.map((g) => cols[g.cid % cols.length]),
    tooltip: {
      formatter: (p) => {
        const x = p.data.pt;
        return `<b>${x.territorio}</b><br/>${x.perfil}<br/>Violencia: ${x.violencia_pct}% | Hurto: ${x.hurto_pct}%<br/>Robo: ${x.robo_pct}% | Extorsión: ${x.extorsion_pct}%`;
      },
    },
    legend: { top: 0, textStyle: { fontSize: 10 } },
    grid: { left: 18, right: 16, top: 56, bottom: 30, containLabel: true },
    xAxis: {
      type: 'value',
      name: `PC1 (${d.varianza_pca[0]}%)`,
      nameLocation: 'middle',
      nameGap: 24,
    },
    yAxis: {
      type: 'value',
      name: `PC2 (${d.varianza_pca[1]}%)`,
      nameLocation: 'middle',
      nameGap: 34,
    },
    series: gruposOrdenados.map((g) => ({
      name: g.nombre,
      type: 'scatter',
      itemStyle: { color: cols[g.cid % cols.length] },
      symbolSize: (v) => Math.max(9, Math.min(34, Math.sqrt(v[2]) / 35)),
      data: g.items,
    })),
  });
  conectarClickGrafico(gCl, (p) => {
    if (p.data && p.data.pt) seleccionarTerritorioCluster(p.data.pt);
  });

  if (!mapaCL) {
    mapaCL = L.map('mapa_cl').setView([-9.5, -75.0], 4.5);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: 'OpenStreetMap',
    }).addTo(mapaCL);
    capaCL = L.layerGroup().addTo(mapaCL);
  }
  capaCL.clearLayers();
  d.puntos.forEach((pt) => {
    const activo = !territorioSeleccionadoCL || territorioSeleccionadoCL === pt.territorio;
    const esSel = territorioSeleccionadoCL === pt.territorio;
    const m = L.circleMarker([pt.lat, pt.lon], {
      radius: nivel === 'regiones' ? (esSel ? 11 : 9) : esSel ? 8 : 6,
      color: esSel ? '#000000' : '#171717',
      fillColor: cols[pt.cluster_id % cols.length],
      fillOpacity: activo ? 0.9 : 0.3,
      weight: esSel ? 3 : 1,
    }).bindTooltip(`<b>${pt.territorio}</b><br/>${pt.perfil}`);
    m.on('click', () => seleccionarTerritorioCluster(pt));
    m.addTo(capaCL);
  });
  setTimeout(() => mapaCL && mapaCL.invalidateSize(), 150);
}

document.addEventListener('DOMContentLoaded', async () => {
  const u = obtenerUsuarioActual();
  if (u && u.rol === 'admin') {
    const b = document.getElementById('btn_reentrenar_ml');
    b.classList.remove('hidden');
    b.onclick = async () => {
      mostrarCargando('Reentrenando modelos...');
      try {
        await apiFetch('/api/ml/reentrenar', { method: 'POST' });
        limpiarCacheNavegador();
        window.location.reload();
      } finally {
        ocultarCargando(true);
      }
    };
  }

  const [opc, res] = await Promise.all([
    consultarApi('/api/filtros'),
    consultarApi('/api/ml/resumen'),
  ]);
  distritosMeta = opc.distritos_meta || [];

  renderizarSelectMultiple('ml_reg_sim', opc.regiones, 'Todas las regiones');
  document.getElementById('ml_reg_sim').value = 'LIMA METROPOLITANA';
  poblarDistritosPorRegion();
  renderizarSelectMultiple('ml_mod_sim', opc.modalidades, 'Hurto');
  document.getElementById('ml_mod_sim').value = 'Extorsión';

  renderizarSelectMultiple('ml_pron_reg', opc.regiones, 'TODAS (Nacional)');
  document.getElementById('ml_pron_reg').value = '';
  renderizarSelectMultiple('ml_pron_mod', opc.modalidades, 'TODAS (Global)');
  document.getElementById('ml_pron_mod').value = '';

  const m = res.metricas;
  const totalPanel =
    (m.demanda_distrital.registros_train || 0) + (m.demanda_distrital.registros_test || 0);
  document.getElementById('tbody_ml_met').innerHTML = [
    {
      nom: '1. Pronóstico Nacional',
      desc: 'Suavizado exponencial post-pandemia (2021+)',
      alg: m.pronostico_nacional.algoritmo,
      met: `MAPE ${m.pronostico_nacional.mape_backtest}%`,
      filas: '103 meses',
    },
    {
      nom: '2. Demanda Distrital',
      desc: 'Predice denuncias esperadas por distrito y mes',
      alg: m.demanda_distrital.algoritmo,
      met: `R2 ${m.demanda_distrital.r2} - MAE ${m.demanda_distrital.mae}`,
      filas: formatearEntero(totalPanel),
    },
    {
      nom: '3. Alerta de Pico (>= +30%)',
      desc: 'Anticipa saltos delictivos anómalos',
      alg: m.alerta_pico.algoritmo,
      met: `ROC-AUC ${m.alerta_pico.roc_auc} - Recall ${m.alerta_pico.recall}%`,
      filas: formatearEntero(totalPanel),
    },
    {
      nom: '4. Anomalías Espacio-Temporales',
      desc: 'Consenso >= 3 de 4 algoritmos no supervisados',
      alg: 'MAD + IF + LOF + OneClassSVM',
      met: `${m.anomalias.Consenso_3_de_4} eventos`,
      filas: '18,746',
    },
    {
      nom: '5. Clustering Territorial',
      desc: 'Agrupa regiones y provincias por perfil delictivo',
      alg: 'K-Means + PCA',
      met: `Silueta ${m.clustering_regiones.silhouette} / ${m.clustering_provincias.silhouette}`,
      filas: '26 / 196',
    },
  ]
    .map(
      (row) => `
    <tr class="hover:bg-neutral-50 dark:hover:bg-neutral-800/60">
      <td class="py-1.5 px-2"><div class="font-semibold">${row.nom}</div><div class="text-[10px] text-neutral-500">${row.desc}</div></td>
      <td class="py-1.5 px-2 text-neutral-600 dark:text-neutral-300">${row.alg}</td>
      <td class="py-1.5 px-2 text-right font-semibold text-emerald-700 dark:text-emerald-400 whitespace-nowrap">${row.met}</td>
      <td class="py-1.5 px-2 text-right text-neutral-500 whitespace-nowrap">${row.filas}</td>
    </tr>
  `
    )
    .join('');

  document.getElementById('ml_reg_sim').onchange = poblarDistritosPorRegion;
  document.getElementById('form_sim_ml').onsubmit = (e) => {
    e.preventDefault();
    ejecutarSimuladorML();
  };
  document.getElementById('ml_pron_reg').onchange = () => {
    territorioSeleccionadoCL = document.getElementById('ml_pron_reg').value || null;
    actualizarPronostico();
    actualizarClustering();
  };
  document.getElementById('ml_pron_mod').onchange = actualizarPronostico;
  document.getElementById('ml_pron_h').onchange = actualizarPronostico;
  document.getElementById('ml_cl_nivel').onchange = () => {
    territorioSeleccionadoCL = null;
    actualizarClustering();
  };
  document.addEventListener('cambioTema', () => {
    actualizarPronostico();
    actualizarClustering();
  });

  if (window.__PDF_CONFIG__ && window.__PDF_CONFIG__.filtros) {
    const f = window.__PDF_CONFIG__.filtros;
    if (f.reg_sim) {
      document.getElementById('ml_reg_sim').value = f.reg_sim;
      poblarDistritosPorRegion();
    }
    if (f.ubigeo) document.getElementById('ml_dist_sim').value = f.ubigeo;
    if (f.modalidad) document.getElementById('ml_mod_sim').value = f.modalidad;
    if (f.anio) document.getElementById('ml_anio_sim').value = String(f.anio);
    if (f.mes) document.getElementById('ml_mes_sim').value = String(f.mes);
    if (f.denuncias_mes_previo !== undefined && f.denuncias_mes_previo !== null)
      document.getElementById('ml_prev_sim').value = String(f.denuncias_mes_previo);
    if (f.pron_region && f.pron_region !== 'TODAS') {
      document.getElementById('ml_pron_reg').value = f.pron_region;
      territorioSeleccionadoCL = f.pron_region;
    }
    if (f.pron_modalidad && f.pron_modalidad !== 'TODAS')
      document.getElementById('ml_pron_mod').value = f.pron_modalidad;
    if (f.pron_horizonte) document.getElementById('ml_pron_h').value = String(f.pron_horizonte);
    if (f.cl_nivel) document.getElementById('ml_cl_nivel').value = f.cl_nivel;
  }
  await Promise.all([ejecutarSimuladorML(), actualizarPronostico(), actualizarClustering()]);
});
registrarExportador(() => ({
  vista: 'analitica_predictiva',
  filtros: {
    reg_sim: document.getElementById('ml_reg_sim')?.value || '',
    ubigeo: document.getElementById('ml_dist_sim')?.value || '',
    modalidad: document.getElementById('ml_mod_sim')?.value || '',
    anio: Number(document.getElementById('ml_anio_sim')?.value || 2026),
    mes: Number(document.getElementById('ml_mes_sim')?.value || 8),
    denuncias_mes_previo:
      document.getElementById('ml_prev_sim')?.value !== ''
        ? Number(document.getElementById('ml_prev_sim').value)
        : null,
    pron_region: document.getElementById('ml_pron_reg')?.value || 'TODAS',
    pron_modalidad: document.getElementById('ml_pron_mod')?.value || 'TODAS',
    pron_horizonte: Number(document.getElementById('ml_pron_h')?.value || 6),
    cl_nivel: document.getElementById('ml_cl_nivel')?.value || 'regiones',
  },
}));
