const PALETA_SIDPOL = [
  '#1E5B34',
  '#E5A912',
  '#C8102E',
  '#257DE0',
  '#9A6A2F',
  '#0D9488',
  '#7C3AED',
  '#0EA5E9',
  '#D97706',
  '#64748B',
];

const PREFIJO_CACHE = 'sidpol_cache_v2_';
const instanciasGraficos = {};
const selectoresBuscables = [];
const historialChatbot = [];
let peticionesActivas = 0;
let obtenerConfigExportacion = null;
let vistaInicialRevelada = false;
let domListo = false;

function intentarRevelarVista() {
  if (vistaInicialRevelada || !domListo || peticionesActivas > 0) return;
  requestAnimationFrame(() => {
    if (!vistaInicialRevelada && domListo && peticionesActivas === 0) {
      vistaInicialRevelada = true;
      document.body.classList.add("sidpol-listo");
      window.dispatchEvent(new Event("resize"));
    }
  });
}

function apiBase() {
  return (window.SIDPOL_CONFIG && window.SIDPOL_CONFIG.API_BASE) || '';
}

function obtenerToken() {
  return localStorage.getItem('sidpol_token') || '';
}

function obtenerUsuarioActual() {
  try {
    return JSON.parse(localStorage.getItem('sidpol_usuario') || 'null');
  } catch (e) {
    return null;
  }
}

function cerrarSesionLocal() {
  localStorage.removeItem('sidpol_token');
  localStorage.removeItem('sidpol_usuario');
  limpiarCacheNavegador();
  window.location.href = './login.html';
}

function esTemaOscuro() {
  return document.documentElement.classList.contains('dark');
}

function sincronizarPaleta() {
  const osc = esTemaOscuro();
  PALETA_SIDPOL[0] = osc ? '#34d399' : '#1E5B34';
  PALETA_SIDPOL[1] = '#E5A912';
  PALETA_SIDPOL[2] = osc ? '#f87171' : '#C8102E';
}

function aplicarFiltrosPdfEnObjeto(estadoObj, camposLista) {
  const cfg = window.__PDF_CONFIG__;
  if (!cfg || !cfg.filtros) return;
  camposLista.forEach((campo) => {
    if (Array.isArray(cfg.filtros[campo])) {
      estadoObj[campo] = cfg.filtros[campo].map(String);
    }
  });
}

function estilizarEje(eje, osc) {
  if (!eje) return eje;
  if (Array.isArray(eje)) return eje.map((x) => estilizarEje(x, osc));
  const cTxt = osc ? '#d4d4d4' : '#525252';
  const cEje = osc ? '#404040' : '#d4d4d4';
  const cSplit = osc ? '#262626' : '#e5e5e5';
  const cp = { ...eje };
  const prevLbl = { ...(cp.axisLabel || {}) };
  if (cp.type === 'value' && !prevLbl.formatter) {
    prevLbl.formatter = (val) => {
      const av = Math.abs(val);
      if (av >= 1000000) return (val / 1000000).toFixed(1).replace(/\.0$/, '') + 'M';
      if (av >= 1000) return (val / 1000).toFixed(1).replace(/\.0$/, '') + 'K';
      return String(val);
    };
    if (prevLbl.hideOverlap === undefined) prevLbl.hideOverlap = true;
    if (cp.splitNumber === undefined) cp.splitNumber = 3;
  } else if (cp.type === 'category' && prevLbl.hideOverlap === undefined) {
    prevLbl.hideOverlap = true;
  }
  cp.axisLabel = { ...prevLbl, color: cTxt };
  cp.nameTextStyle = { ...(cp.nameTextStyle || {}), color: cTxt };
  cp.axisLine = { ...(cp.axisLine || {}), lineStyle: { color: cEje } };
  if (cp.type === 'value') {
    cp.splitLine = { ...(cp.splitLine || {}), lineStyle: { color: cSplit } };
  }
  return cp;
}

function aplicarTemaGrafico(opcion) {
  const osc = esTemaOscuro();
  const cTxt = osc ? '#d4d4d4' : '#525252';
  const cBorde = osc ? '#404040' : '#e5e5e5';
  const cp = { ...opcion };
  if (window.__PDF_CONFIG__) {
    cp.animation = false;
    cp.animationDuration = 0;
    cp.animationDurationUpdate = 0;
  } else {
    cp.animationDurationUpdate = 400;
  }

  if (cp.tooltip) {
    cp.tooltip = {
      ...cp.tooltip,
      backgroundColor: osc ? '#171717' : '#ffffff',
      borderColor: cBorde,
      textStyle: { color: osc ? '#f5f5f5' : '#171717' },
    };
  }
  if (cp.legend) {
    cp.legend = { ...cp.legend, textStyle: { ...(cp.legend.textStyle || {}), color: cTxt } };
  }
  if (cp.xAxis) cp.xAxis = estilizarEje(cp.xAxis, osc);
  if (cp.yAxis) cp.yAxis = estilizarEje(cp.yAxis, osc);
  if (Array.isArray(cp.series)) {
    cp.series = cp.series.map((s) => {
      const conCursor = { cursor: 'pointer', ...s };
      if (s.type === 'pie' || s.type === 'treemap') {
        return {
          ...conCursor,
          itemStyle: {
            ...(s.itemStyle || {}),
            borderColor: osc ? '#171717' : '#ffffff',
            borderWidth: s.type === 'treemap' ? 1 : 2,
          },
        };
      }
      return conCursor;
    });
  }
  return cp;
}

function obtenerGrafico(id) {
  const el = document.getElementById(id);
  if (!el) return null;
  if (instanciasGraficos[id]) return instanciasGraficos[id];
  const inst = echarts.init(el);
  const orig = inst.setOption.bind(inst);
  inst.setOption = (op, opts) => {
    sincronizarPaleta();
    return orig(aplicarTemaGrafico(op), opts === undefined ? { notMerge: true } : opts);
  };
  instanciasGraficos[id] = inst;
  return inst;
}

window.addEventListener('resize', () => {
  Object.values(instanciasGraficos).forEach((g) => g && g.resize());
});

window.addEventListener('pageshow', () => {
  ocultarCargando(true);
});

function formatearEntero(v) {
  return Number(v || 0).toLocaleString('es-PE');
}

function formatearDecimal(v, d = 2) {
  return Number(v || 0).toLocaleString('es-PE', {
    minimumFractionDigits: d,
    maximumFractionDigits: d,
  });
}

function formatearPct(v, d = 2) {
  return formatearDecimal(v, d) + '%';
}

function alternarFiltro(lista, valor) {
  if (valor === null || valor === undefined || valor === '') return;
  const txt = String(valor);
  const idx = lista.indexOf(txt);
  if (idx >= 0) lista.splice(idx, 1);
  else lista.push(txt);
}

function conectarClickGrafico(grafico, fn) {
  if (!grafico) return;
  grafico.off('click');
  grafico.on('click', (p) => {
    if (p && (p.name !== undefined || p.data)) fn(p);
  });
}

function mostrarCargando(msg = 'Procesando consulta...') {
  peticionesActivas += 1;
  const ov = document.getElementById('overlay_cargando');
  const tx = document.getElementById('texto_cargando');
  if (tx) tx.textContent = msg;
  if (ov) {
    ov.classList.remove('hidden');
    ov.classList.add('flex');
  }
}

function ocultarCargando(forzar = false) {
  peticionesActivas = forzar ? 0 : Math.max(0, peticionesActivas - 1);
  if (peticionesActivas === 0) {
    const ov = document.getElementById('overlay_cargando');
    if (ov) {
      ov.classList.add('hidden');
      ov.classList.remove('flex');
    }
    intentarRevelarVista();
  }
}

function limpiarCacheNavegador() {
  try {
    const keys = [];
    for (let i = 0; i < sessionStorage.length; i += 1) {
      const k = sessionStorage.key(i);
      if (k && k.startsWith('sidpol_cache_')) keys.push(k);
    }
    keys.forEach((k) => sessionStorage.removeItem(k));
    sessionStorage.removeItem('sidpol_precarga_v2');
  } catch (e) {}
}

function construirUrlConsulta(ruta, filtros) {
  const params = new URLSearchParams();
  Object.entries(filtros || {}).forEach(([k, v]) => {
    if (v === null || v === undefined || v === '') return;
    if (Array.isArray(v)) {
      v.forEach((it) => {
        if (it !== null && it !== undefined && it !== '') params.append(k, it);
      });
    } else {
      params.append(k, v);
    }
  });
  const q = params.toString();
  return apiBase() + (q ? `${ruta}?${q}` : ruta);
}

async function apiFetch(ruta, opciones = {}) {
  const token = obtenerToken();
  const headers = { ...(opciones.headers || {}) };
  if (token) headers['Authorization'] = `Bearer ${token}`;
  const trackInit = !vistaInicialRevelada && ruta.startsWith('/api/ml/');
  if (trackInit) mostrarCargando('Cargando modelos predictivos...');
  try {
    const resp = await fetch(apiBase() + ruta, { ...opciones, headers });
    if (resp.status === 401) {
      cerrarSesionLocal();
      throw new Error('Sesión expirada');
    }
    return resp;
  } finally {
    if (trackInit) ocultarCargando();
  }
}

async function consultarApi(ruta, filtros = {}, msg = 'Cargando indicadores SIDPOL...') {
  const url = construirUrlConsulta(ruta, filtros);
  if (!window.__PDF_CONFIG__) {
    try {
      const cached = sessionStorage.getItem(PREFIJO_CACHE + url);
      if (cached) return JSON.parse(cached);
    } catch (e) {}
  }

  mostrarCargando(msg);
  try {
    const resp = await fetch(url, { headers: { Authorization: `Bearer ${obtenerToken()}` } });
    if (resp.status === 401) {
      cerrarSesionLocal();
      return {};
    }
    if (!resp.ok) throw new Error('Error HTTP ' + resp.status);
    const data = await resp.json();
    if (!window.__PDF_CONFIG__) {
      try {
        sessionStorage.setItem(PREFIJO_CACHE + url, JSON.stringify(data));
      } catch (e) {}
    }
    return data;
  } finally {
    ocultarCargando();
  }
}

async function precargarReportesIniciales() {
  if (window.__PDF_CONFIG__) return;
  try {
    if (sessionStorage.getItem('sidpol_precarga_v2') === '1') return;
  } catch (e) {}

  const estadoEl = document.getElementById('estado_precarga');
  if (estadoEl) estadoEl.textContent = 'Precargando vistas...';

  const rutas = [
    '/api/filtros',
    '/api/resumen-general',
    '/api/tendencia-evolucion',
    '/api/analisis-territorial',
    '/api/jerarquia-geografica',
    '/api/modalidades-delitos',
    '/api/estacionalidad-olap',
    '/api/dax-indicadores',
    '/api/dax-tiempo',
    '/api/ml/resumen',
    '/api/ml/anomalias?region=TODAS&modalidad=TODAS&tipo=TODOS',
    '/api/ml/clustering?nivel=regiones',
  ];

  const token = obtenerToken();
  await Promise.all(
    rutas.map(async (r) => {
      const fullUrl = apiBase() + r;
      try {
        if (sessionStorage.getItem(PREFIJO_CACHE + fullUrl)) return;
        const resp = await fetch(fullUrl, { headers: { Authorization: `Bearer ${token}` } });
        if (resp.ok) {
          const txt = await resp.text();
          sessionStorage.setItem(PREFIJO_CACHE + fullUrl, txt);
        }
      } catch (e) {}
    })
  );

  try {
    sessionStorage.setItem('sidpol_precarga_v2', '1');
  } catch (e) {}
  if (estadoEl) estadoEl.textContent = '';
}

function renderizarChipsActivos(idCont, grupos, alCambiar, alLimpiar) {
  const cont = document.getElementById(idCont);
  if (!cont) return;
  const activos = [];
  grupos.forEach((g) => {
    (g.lista || []).forEach((val) =>
      activos.push({ etiqueta: g.etiqueta, valor: val, lista: g.lista, extra: g.extra })
    );
  });
  if (activos.length === 0) {
    cont.classList.add('hidden');
    cont.classList.remove('flex');
    cont.innerHTML = '';
    return;
  }
  cont.classList.remove('hidden');
  cont.classList.add('flex');
  cont.innerHTML = `<span class="text-[11px] font-medium text-neutral-500 dark:text-neutral-400">Filtros activos:</span>`;
  activos.forEach((it) => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className =
      'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium bg-emerald-100 dark:bg-emerald-500/20 text-emerald-900 dark:text-emerald-300 border border-emerald-300 dark:border-emerald-500/40 hover:bg-emerald-200 dark:hover:bg-emerald-500/30 transition-colors';
    btn.innerHTML = `<span>${it.etiqueta}: <b>${it.valor}</b></span><span class="font-bold">&times;</span>`;
    btn.onclick = () => {
      const i = it.lista.indexOf(it.valor);
      if (i >= 0) it.lista.splice(i, 1);
      if (it.extra) it.extra();
      alCambiar();
    };
    cont.appendChild(btn);
  });
  if (alLimpiar && !window.__PDF_CONFIG__) {
    const bLim = document.createElement('button');
    bLim.type = 'button';
    bLim.textContent = 'Quitar todos';
    bLim.className =
      'ml-auto text-[11px] font-medium text-neutral-600 dark:text-neutral-300 hover:underline';
    bLim.onclick = alLimpiar;
    cont.appendChild(bLim);
  }
}

function renderizarBotonesFiltro(idCont, opciones, selActual, alCambiar) {
  const cont = document.getElementById(idCont);
  if (!cont) return;
  cont.innerHTML = '';
  const bTodos = document.createElement('button');
  bTodos.type = 'button';
  bTodos.textContent = 'Todos';
  bTodos.className =
    selActual.length === 0
      ? 'px-2.5 py-1 text-xs font-medium rounded-xl bg-emerald-800 dark:bg-emerald-500 text-white dark:text-neutral-950 transition-colors'
      : 'px-2.5 py-1 text-xs font-medium rounded-xl bg-white dark:bg-neutral-800 border border-neutral-200 dark:border-neutral-700 text-neutral-700 dark:text-neutral-300 hover:bg-neutral-50 dark:hover:bg-neutral-700 transition-colors';
  bTodos.onclick = () => {
    selActual.length = 0;
    renderizarBotonesFiltro(idCont, opciones, selActual, alCambiar);
    alCambiar();
  };
  cont.appendChild(bTodos);

  opciones.forEach((op) => {
    const act = selActual.includes(String(op));
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = op;
    btn.className = act
      ? 'px-2.5 py-1 text-xs font-medium rounded-xl bg-amber-400 text-neutral-950 font-semibold transition-colors'
      : 'px-2.5 py-1 text-xs font-medium rounded-xl bg-white dark:bg-neutral-800 border border-neutral-200 dark:border-neutral-700 text-neutral-700 dark:text-neutral-300 hover:bg-neutral-50 dark:hover:bg-neutral-700 transition-colors';
    btn.onclick = () => {
      const sOp = String(op);
      const idx = selActual.indexOf(sOp);
      if (idx >= 0) selActual.splice(idx, 1);
      else selActual.push(sOp);
      renderizarBotonesFiltro(idCont, opciones, selActual, alCambiar);
      alCambiar();
    };
    cont.appendChild(btn);
  });
}

function renderizarSelectMultiple(idSel, opciones, textoTodos = 'Todos') {
  const sel = document.getElementById(idSel);
  if (!sel) return;
  sel.innerHTML = `<option value="">${textoTodos}</option>`;
  opciones.forEach((op) => {
    const o = document.createElement('option');
    o.value = op;
    o.textContent = op;
    sel.appendChild(o);
  });
}

function cerrarSelectoresBuscables(ex = null) {
  selectoresBuscables.forEach((s) => s.envoltura !== ex && s.cerrar());
}

function construirSelectorBuscable(sel) {
  const desc = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value');
  const wrap = document.createElement('div');
  wrap.className = 'relative w-full';
  sel.parentNode.insertBefore(wrap, sel);
  wrap.appendChild(sel);
  sel.tabIndex = -1;
  sel.className = 'sr-only';

  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className =
    'w-full flex items-center justify-between gap-2 rounded-xl border border-neutral-200 dark:border-neutral-700 bg-neutral-50 dark:bg-neutral-800 hover:bg-neutral-100/80 dark:hover:bg-neutral-700/70 px-3 py-2 text-xs font-medium text-neutral-800 dark:text-neutral-100 text-left transition-all duration-200 cursor-pointer';
  btn.innerHTML = `<span class="truncate flex-1" data-txt>Todos</span><svg class="w-4 h-4 shrink-0 text-neutral-400 transition-transform duration-200" data-flecha fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M6 9l6 6 6-6"/></svg>`;
  wrap.appendChild(btn);

  const panel = document.createElement('div');
  panel.className =
    'absolute top-[calc(100%+6px)] left-0 min-w-full w-max max-w-[min(360px,calc(100vw-2rem))] z-50 rounded-2xl border border-neutral-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 shadow-2xl overflow-hidden transition-all duration-150 origin-top opacity-0 -translate-y-1 scale-[0.98] pointer-events-none';
  panel.innerHTML = `
    <div class="p-2.5 border-b border-neutral-100 dark:border-neutral-800 bg-neutral-50 dark:bg-neutral-800/70">
      <div class="flex items-center gap-2 rounded-xl border border-neutral-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 px-2.5 py-1.5 focus-within:border-emerald-600 focus-within:ring-2 focus-within:ring-emerald-600/20">
        <svg class="w-3.5 h-3.5 shrink-0 text-neutral-400" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/></svg>
        <input type="text" placeholder="Buscar..." class="w-full bg-transparent text-xs outline-none text-neutral-900 dark:text-neutral-100" data-busq />
        <button type="button" class="hidden text-xs font-bold text-neutral-400 hover:text-neutral-700 dark:hover:text-neutral-200 px-1" data-limpiar-busq>&times;</button>
      </div>
      <div class="flex items-center justify-between mt-1.5 px-0.5 text-[10px] text-neutral-500 dark:text-neutral-400">
        <span data-contador>0 opciones</span>
        <span>Flechas y Enter</span>
      </div>
    </div>
    <div class="max-h-60 overflow-y-auto p-1.5 space-y-0.5" data-lista></div>
  `;
  wrap.appendChild(panel);

  const txtEl = btn.querySelector('[data-txt]');
  const flechaSvg = btn.querySelector('[data-flecha]');
  const inpBusq = panel.querySelector('[data-busq]');
  const btnLimpiarBusq = panel.querySelector('[data-limpiar-busq]');
  const contadorEl = panel.querySelector('[data-contador]');
  const listaEl = panel.querySelector('[data-lista]');

  let abierto = false;
  let indiceFoco = -1;
  let filtradas = [];

  function syncBtnText() {
    const val = desc.get.call(sel);
    const match = Array.from(sel.options).find((o) => o.value === val);
    txtEl.textContent = match
      ? match.textContent
      : sel.options[0]
        ? sel.options[0].textContent
        : 'Todos';
  }

  function seleccionarValor(nv) {
    const prev = desc.get.call(sel);
    desc.set.call(sel, nv);
    syncBtnText();
    cerrar();
    if (prev !== nv) sel.dispatchEvent(new Event('change', { bubbles: true }));
  }

  function renderLista() {
    const q = (inpBusq.value || '').trim().toLowerCase();
    btnLimpiarBusq.classList.toggle('hidden', q.length === 0);
    const ops = Array.from(sel.options).map((o) => ({ v: o.value, t: o.textContent }));
    filtradas = q ? ops.filter((o) => o.t.toLowerCase().includes(q)) : ops;
    contadorEl.textContent = `${filtradas.length} ${filtradas.length === 1 ? 'opción' : 'opciones'}`;

    if (filtradas.length === 0) {
      listaEl.innerHTML = `<div class="py-5 px-3 text-center text-xs text-neutral-400">Sin coincidencias</div>`;
      return;
    }

    const val = desc.get.call(sel);
    listaEl.innerHTML = filtradas
      .map((o, idx) => {
        const act = o.v === val;
        const foco = idx === indiceFoco;
        let cls =
          'relative w-full flex items-center justify-between gap-2 pl-3.5 pr-2.5 py-2 rounded-xl text-xs text-left cursor-pointer transition-colors ';
        if (act)
          cls +=
            'bg-emerald-50 dark:bg-emerald-500/20 font-semibold text-emerald-900 dark:text-emerald-200';
        else if (foco)
          cls += 'bg-neutral-100 dark:bg-neutral-800 text-neutral-900 dark:text-neutral-100';
        else
          cls +=
            'text-neutral-700 dark:text-neutral-300 hover:bg-neutral-100 dark:hover:bg-neutral-800';

        const barra = act
          ? `<span class="absolute left-1 top-1.5 bottom-1.5 w-[3px] rounded-full bg-emerald-600"></span>`
          : '';
        const chk = act
          ? `<svg class="w-4 h-4 shrink-0 text-emerald-600 dark:text-emerald-400" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"><path d="M5 13l4 4L19 7"/></svg>`
          : '';
        return `<button type="button" data-idx="${idx}" class="${cls}">${barra}<span class="truncate">${escaparHtml(o.t)}</span>${chk}</button>`;
      })
      .join('');

    listaEl.querySelectorAll('button[data-idx]').forEach((b) => {
      b.onclick = (e) => {
        e.stopPropagation();
        const item = filtradas[Number(b.dataset.idx)];
        if (item) seleccionarValor(item.v);
      };
    });

    if (indiceFoco >= 0) {
      const elFoco = listaEl.querySelector(`button[data-idx="${indiceFoco}"]`);
      if (elFoco) elFoco.scrollIntoView({ block: 'nearest' });
    }
  }

  function abrir() {
    cerrarSelectoresBuscables(wrap);
    abierto = true;
    wrap.classList.add('z-50');
    btn.classList.add('border-emerald-600', 'ring-2', 'ring-emerald-600/20');
    flechaSvg.classList.add('rotate-180');
    panel.classList.remove(
      'opacity-0',
      '-translate-y-1',
      'scale-[0.98]',
      'pointer-events-none',
      'right-0'
    );
    panel.classList.add(
      'opacity-100',
      'translate-y-0',
      'scale-100',
      'pointer-events-auto',
      'left-0'
    );
    inpBusq.value = '';
    indiceFoco = -1;
    renderLista();
    requestAnimationFrame(() => {
      const rect = panel.getBoundingClientRect();
      if (rect.right > window.innerWidth - 12) {
        panel.classList.remove('left-0');
        panel.classList.add('right-0');
      }
      inpBusq.focus();
    });
  }

  function cerrar() {
    if (!abierto) return;
    abierto = false;
    wrap.classList.remove('z-50');
    btn.classList.remove('border-emerald-600', 'ring-2', 'ring-emerald-600/20');
    flechaSvg.classList.remove('rotate-180');
    panel.classList.add('opacity-0', '-translate-y-1', 'scale-[0.98]', 'pointer-events-none');
    panel.classList.remove('opacity-100', 'translate-y-0', 'scale-100', 'pointer-events-auto');
  }

  btn.onclick = (e) => {
    e.stopPropagation();
    abierto ? cerrar() : abrir();
  };
  panel.onclick = (e) => e.stopPropagation();
  inpBusq.oninput = () => {
    indiceFoco = -1;
    renderLista();
  };
  btnLimpiarBusq.onclick = (e) => {
    e.stopPropagation();
    inpBusq.value = '';
    indiceFoco = -1;
    renderLista();
    inpBusq.focus();
  };
  inpBusq.onkeydown = (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (filtradas.length > 0) {
        indiceFoco = Math.min(filtradas.length - 1, indiceFoco + 1);
        renderLista();
      }
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      if (filtradas.length > 0) {
        indiceFoco = Math.max(0, indiceFoco - 1);
        renderLista();
      }
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (indiceFoco >= 0 && filtradas[indiceFoco]) seleccionarValor(filtradas[indiceFoco].v);
      else if (filtradas.length === 1) seleccionarValor(filtradas[0].v);
    } else if (e.key === 'Escape') {
      e.preventDefault();
      cerrar();
      btn.focus();
    }
  };

  Object.defineProperty(sel, 'value', {
    get() {
      return desc.get.call(this);
    },
    set(v) {
      desc.set.call(this, v);
      syncBtnText();
      if (abierto) renderLista();
    },
    configurable: true,
  });
  new MutationObserver(() => {
    syncBtnText();
    if (abierto) renderLista();
  }).observe(sel, { childList: true, subtree: true });
  syncBtnText();
  selectoresBuscables.push({ envoltura: wrap, cerrar });
}

function registrarExportador(fn) {
  obtenerConfigExportacion = fn;
}

async function descargarExportacion(formato) {
  const vista = document.body.getAttribute('data-vista') || 'resumen_general';
  const cfg =
    typeof obtenerConfigExportacion === 'function'
      ? obtenerConfigExportacion()
      : { vista, filtros: {} };
  mostrarCargando(`Generando archivo ${formato.toUpperCase()}...`);
  try {
    const resp = await apiFetch(`/api/exportar/${formato}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(cfg),
    });
    if (!resp.ok) throw new Error('Error al exportar');
    const blob = await resp.blob();
    const dispo = resp.headers.get('Content-Disposition') || '';
    const m = dispo.match(/filename="?([^"]+)"?/i);
    const nom = m ? m[1] : `SIDPOL_${cfg.vista}.${formato}`;
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = nom;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  } finally {
    ocultarCargando();
  }
}

function escaparHtml(t) {
  return String(t || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function formatearInlineMarkdown(texto) {
  const codigos = [];
  let res = texto.replace(/`([^`]+)`/g, (_, codigo) => {
    const token = '@@COD_' + codigos.length + '@@';
    codigos.push(
      '<code class="px-1.5 py-0.5 rounded-md bg-neutral-200/80 dark:bg-neutral-700 text-neutral-900 dark:text-emerald-300 font-mono text-[11px]">' +
        codigo +
        '</code>'
    );
    return token;
  });
  res = res.replace(
    /\*\*(.+?)\*\*/g,
    '<strong class="font-semibold text-neutral-900 dark:text-white">$1</strong>'
  );
  res = res.replace(/\*([^*\n]+?)\*/g, '<em class="italic">$1</em>');
  codigos.forEach((htmlCod, idx) => {
    res = res.replace('@@COD_' + idx + '@@', htmlCod);
  });
  return res;
}

function renderizarMarkdownSeguro(mdTexto) {
  let texto = escaparHtml(mdTexto).replace(/\r\n/g, '\n');
  const bloquesCodigo = [];
  texto = texto.replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (_, lang, code) => {
    const token = '@@BLOQUE_' + bloquesCodigo.length + '@@';
    const etiqueta = lang
      ? '<div class="text-[10px] uppercase tracking-wider text-neutral-400 mb-1">' + lang + '</div>'
      : '';
    bloquesCodigo.push(
      '<pre class="my-2 p-2.5 rounded-xl bg-neutral-900 dark:bg-neutral-950 text-emerald-300 text-[11px] font-mono overflow-x-auto border border-neutral-800">' +
        etiqueta +
        '<code>' +
        code.trimEnd() +
        '</code></pre>'
    );
    return token;
  });

  const lineas = texto.split('\n');
  const salida = [];
  let i = 0;

  while (i < lineas.length) {
    const linea = lineas[i];
    const rec = linea.trim();

    if (!rec) {
      i += 1;
      continue;
    }
    if (rec.startsWith('@@BLOQUE_')) {
      salida.push(rec);
      i += 1;
      continue;
    }

    if (
      rec.includes('|') &&
      i + 1 < lineas.length &&
      /^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?$/.test(lineas[i + 1].trim())
    ) {
      const parsearFila = (filaTxt) => {
        let f = filaTxt.trim();
        if (f.startsWith('|')) f = f.slice(1);
        if (f.endsWith('|')) f = f.slice(0, -1);
        return f.split('|').map((cel) => formatearInlineMarkdown(cel.trim()));
      };
      const cabeceras = parsearFila(rec);
      i += 2;
      const filasTbl = [];
      while (i < lineas.length && lineas[i].trim().includes('|')) {
        filasTbl.push(parsearFila(lineas[i]));
        i += 1;
      }
      const thHtml = cabeceras
        .map(
          (h) =>
            '<th class="py-1.5 px-2 font-semibold text-neutral-700 dark:text-neutral-200 whitespace-nowrap">' +
            h +
            '</th>'
        )
        .join('');
      const bodyHtml = filasTbl
        .map((fila) => {
          const tds = fila
            .map(
              (c) => '<td class="py-1.5 px-2 text-neutral-700 dark:text-neutral-300">' + c + '</td>'
            )
            .join('');
          return '<tr class="border-t border-neutral-200 dark:border-neutral-700">' + tds + '</tr>';
        })
        .join('');
      salida.push(
        '<div class="my-2 overflow-x-auto rounded-xl border border-neutral-200 dark:border-neutral-700 bg-white dark:bg-neutral-900"><table class="w-full text-[11px] text-left"><thead class="bg-neutral-100 dark:bg-neutral-800"><tr>' +
          thHtml +
          '</tr></thead><tbody>' +
          bodyHtml +
          '</tbody></table></div>'
      );
      continue;
    }

    const matchTitulo = rec.match(/^(#{1,4})\s+(.+)$/);
    if (matchTitulo) {
      const nivel = matchTitulo[1].length;
      const cls =
        nivel <= 2
          ? 'text-[13px] font-bold text-neutral-900 dark:text-white mt-2.5 mb-1'
          : 'text-xs font-semibold text-neutral-900 dark:text-neutral-100 mt-2 mb-0.5';
      salida.push('<div class="' + cls + '">' + formatearInlineMarkdown(matchTitulo[2]) + '</div>');
      i += 1;
      continue;
    }

    if (/^(-{3,}|\*{3,})$/.test(rec)) {
      salida.push('<hr class="my-2 border-neutral-200 dark:border-neutral-700" />');
      i += 1;
      continue;
    }

    if (/^&gt;\s?(.*)$/.test(rec)) {
      const citas = [];
      while (i < lineas.length && /^&gt;\s?(.*)$/.test(lineas[i].trim())) {
        citas.push(formatearInlineMarkdown(lineas[i].trim().replace(/^&gt;\s?/, '')));
        i += 1;
      }
      salida.push(
        '<blockquote class="my-1.5 pl-2.5 border-l-2 border-emerald-600 text-neutral-600 dark:text-neutral-300 italic">' +
          citas.join('<br/>') +
          '</blockquote>'
      );
      continue;
    }

    if (/^[-*]\s+(.+)$/.test(rec)) {
      const items = [];
      while (i < lineas.length && /^[-*]\s+(.+)$/.test(lineas[i].trim())) {
        items.push(
          '<li>' + formatearInlineMarkdown(lineas[i].trim().replace(/^[-*]\s+/, '')) + '</li>'
        );
        i += 1;
      }
      salida.push('<ul class="my-1.5 pl-4 list-disc space-y-1">' + items.join('') + '</ul>');
      continue;
    }

    if (/^\d+\.\s+(.+)$/.test(rec)) {
      const items = [];
      while (i < lineas.length && /^\d+\.\s+(.+)$/.test(lineas[i].trim())) {
        items.push(
          '<li>' + formatearInlineMarkdown(lineas[i].trim().replace(/^\d+\.\s+/, '')) + '</li>'
        );
        i += 1;
      }
      salida.push('<ol class="my-1.5 pl-4 list-decimal space-y-1">' + items.join('') + '</ol>');
      continue;
    }

    const parrafos = [];
    while (
      i < lineas.length &&
      lineas[i].trim() !== '' &&
      !lineas[i].trim().startsWith('@@BLOQUE_') &&
      !/^(#{1,4})\s+/.test(lineas[i].trim()) &&
      !/^(-{3,}|\*{3,})$/.test(lineas[i].trim()) &&
      !/^[-*]\s+/.test(lineas[i].trim()) &&
      !/^\d+\.\s+/.test(lineas[i].trim()) &&
      !/^&gt;\s?/.test(lineas[i].trim()) &&
      !(
        lineas[i].trim().includes('|') &&
        i + 1 < lineas.length &&
        /^\|?\s*:?-{3,}:?/.test(lineas[i + 1].trim())
      )
    ) {
      parrafos.push(formatearInlineMarkdown(lineas[i].trim()));
      i += 1;
    }
    salida.push('<p class="my-1 leading-relaxed">' + parrafos.join('<br/>') + '</p>');
  }

  let htmlFinal = salida.join('');
  bloquesCodigo.forEach((bloque, idx) => {
    htmlFinal = htmlFinal.replace('@@BLOQUE_' + idx + '@@', bloque);
  });
  return htmlFinal;
}

const SUGERENCIAS_SIDPOL = [
  '¿Cuántas denuncias hay en total y cuánto bajaron en 2025?',
  '¿Cuáles son los 5 distritos de Lima con más denuncias en 2025?',
  '¿Cómo evolucionó la extorsión del 2018 al 2025?',
  '¿Qué modalidad predomina en cada región?',
  '¿Cuál es el pronóstico de denuncias para los próximos 6 meses?',
  'Haz una predicción LightGBM para Lima Cercado en Extorsión',
  '¿Qué anomalías detectó el sistema en 2020 y 2025?',
  'Muestra en SQL las 5 regiones con más hurtos',
];

function montarShellAplicacion() {
  const token = obtenerToken();
  const usuario = obtenerUsuarioActual();
  if (!token || !usuario) {
    window.location.replace('./login.html');
    return false;
  }

  const vista = document.body.getAttribute('data-vista') || 'resumen_general';
  const titulo = document.body.getAttribute('data-titulo') || 'SIDPOL BI';
  const contenidoActual = document.getElementById('contenido_vista');

  const gruposNav = [
    {
      grupo: 'Panorama General',
      items: [
        { id: 'resumen_general', href: './resumen_general.html', texto: 'Resumen Ejecutivo' },
        {
          id: 'tendencia_evolucion',
          href: './tendencia_evolucion.html',
          texto: 'Tendencia y Variaciones',
        },
      ],
    },
    {
      grupo: 'Análisis Territorial',
      items: [
        {
          id: 'analisis_territorial',
          href: './analisis_territorial.html',
          texto: 'Mapa Territorial',
        },
        {
          id: 'jerarquia_geografica',
          href: './jerarquia_geografica.html',
          texto: 'Jerarquía Región-Distrito',
        },
      ],
    },
    {
      grupo: 'Delitos y Cubo OLAP',
      items: [
        {
          id: 'modalidades_delitos',
          href: './modalidades_delitos.html',
          texto: 'Modalidades Delictivas',
        },
        {
          id: 'estacionalidad_olap',
          href: './estacionalidad_olap.html',
          texto: 'Estacionalidad y OLAP',
        },
      ],
    },
    {
      grupo: 'Indicadores DAX',
      items: [
        {
          id: 'indicadores_dax_logica',
          href: './indicadores_dax_logica.html',
          texto: 'DAX Lógica y Texto',
        },
        {
          id: 'indicadores_dax_tiempo',
          href: './indicadores_dax_tiempo.html',
          texto: 'Calendario DAX Tiempo',
        },
      ],
    },
    {
      grupo: 'Inteligencia Artificial',
      items: [
        {
          id: 'anomalias_tendencias',
          href: './anomalias_tendencias.html',
          texto: 'Detección de Anomalías',
        },
        {
          id: 'analitica_predictiva',
          href: './analitica_predictiva.html',
          texto: 'Machine Learning y Pronóstico',
        },
      ],
    },
  ];

  if (usuario.rol === 'admin') {
    gruposNav.push({
      grupo: 'Administración',
      items: [
        { id: 'admin_usuarios', href: './admin_usuarios.html', texto: 'Gestión de Usuarios' },
      ],
    });
  }

  const navHtml = gruposNav
    .map(
      (g) => `
    <div>
      <div class="px-3 mb-1.5 text-[10px] font-bold uppercase tracking-wider text-neutral-400 dark:text-neutral-500">${g.grupo}</div>
      <div class="space-y-1">
        ${g.items
          .map((it) => {
            const act = it.id === vista;
            return `<a href="${it.href}" class="enlace_vista flex items-center px-3 py-2 rounded-xl text-xs transition-colors ${act ? 'bg-emerald-50 dark:bg-emerald-500/20 text-emerald-900 dark:text-emerald-300 font-semibold border-l-2 border-emerald-700 dark:border-emerald-400' : 'text-neutral-600 dark:text-neutral-400 hover:bg-neutral-50 dark:hover:bg-neutral-800'}">${it.texto}</a>`;
          })
          .join('')}
      </div>
    </div>
  `
    )
    .join('');

  const docsUrl = apiBase() + '/docs';
  const shell = document.createElement('div');
  shell.innerHTML = `
    <div id="velo_tema" class="fixed inset-0 z-50 pointer-events-none opacity-0 bg-neutral-950/20 dark:bg-white/10 backdrop-blur-[2px] transition-opacity duration-300"></div>
    <div id="overlay_cargando" class="fixed inset-0 z-50 hidden items-center justify-center bg-neutral-900/25 dark:bg-black/50 backdrop-blur-sm">
      <div class="bg-white dark:bg-neutral-900 border border-neutral-200 dark:border-neutral-800 rounded-2xl px-6 py-4 shadow-xl flex items-center gap-4">
        <div class="w-7 h-7 border-4 border-neutral-200 border-t-emerald-700 rounded-full animate-spin"></div>
        <div>
          <div id="texto_cargando" class="text-sm font-semibold">Cargando...</div>
          <div class="text-xs text-neutral-500">Consultando Data Mart DW_SIDPOL</div>
        </div>
      </div>
    </div>
    <div id="fondo_menu" class="fixed inset-0 z-30 bg-neutral-900/40 backdrop-blur-sm hidden lg:hidden"></div>
    <div class="min-h-screen flex">
      <aside id="barra_lateral" class="fixed inset-y-0 left-0 z-40 w-64 shrink-0 bg-white dark:bg-neutral-900 border-r border-neutral-200 dark:border-neutral-800 flex flex-col justify-between transition-transform duration-300 -translate-x-full lg:translate-x-0 lg:sticky lg:top-0 lg:h-screen overflow-y-auto">
        <div>
          <div class="px-4 py-4 border-b border-neutral-100 dark:border-neutral-800 flex items-center gap-2.5">
            <img src="./assets/img/logo_pnp.png" alt="PNP" class="h-9 w-9 object-contain shrink-0" onerror="this.classList.add('hidden')" />
            <div class="min-w-0 flex-1">
              <div class="text-sm font-bold text-emerald-800 dark:text-emerald-400 truncate">PNP - SIDPOL BI</div>
              <div class="text-[11px] text-neutral-500 truncate">UNCP - FIS - 2018 - 2026</div>
            </div>
            <button id="btn_cerrar_menu" type="button" class="lg:hidden p-1 text-neutral-500">&times;</button>
          </div>
          <nav class="p-3 space-y-4">${navHtml}</nav>
        </div>
        <div class="p-3 space-y-2.5 border-t border-neutral-100 dark:border-neutral-800">
          <div class="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-neutral-50 dark:bg-neutral-800/70 border border-neutral-200 dark:border-neutral-700">
            <div class="min-w-0">
              <div class="text-xs font-semibold truncate">${escaparHtml(usuario.usuario)}</div>
              <div class="text-[10px] uppercase text-emerald-700 dark:text-emerald-400 font-bold">${escaparHtml(usuario.rol)}</div>
            </div>
            <button id="btn_salir" type="button" class="px-2.5 py-1 rounded-lg text-[11px] border border-neutral-200 dark:border-neutral-600 hover:bg-red-50 dark:hover:bg-red-500/20 text-red-700 dark:text-red-300">Salir</button>
          </div>
          <div class="bg-neutral-50 dark:bg-neutral-800/60 border border-neutral-200 dark:border-neutral-700 rounded-2xl p-3">
            <div class="flex items-center justify-between gap-1">
              <span class="text-xs font-semibold">DW_SIDPOL</span>
              <span class="px-2 py-0.5 rounded-full text-[10px] font-medium bg-emerald-100 dark:bg-emerald-500/20 text-emerald-800 dark:text-emerald-300">369,099 hechos</span>
            </div>
            ${usuario.rol === 'admin' ? `<button id="btn_recargar_datos" class="w-full mt-2 py-1.5 px-3 rounded-xl bg-emerald-800 hover:bg-emerald-700 text-white text-xs font-medium transition-colors">Recargar Data Mart</button>` : ''}
          </div>
        </div>
      </aside>

      <div class="flex-1 min-w-0 flex flex-col">
        <header class="bg-white dark:bg-neutral-900 border-b border-neutral-200 dark:border-neutral-800 px-4 sm:px-6 py-3 flex items-center justify-between gap-3">
          <div class="flex items-center gap-3 min-w-0">
            <button id="btn_abrir_menu" type="button" class="lg:hidden p-2 rounded-xl border border-neutral-200 dark:border-neutral-700 text-xs">Menu</button>
            <img src="./assets/img/logo_uncp.png" alt="UNCP" class="h-8 w-8 object-contain shrink-0 dark:bg-white/90 dark:rounded-lg dark:p-0.5" onerror="this.classList.add('hidden')" />
            <img src="./assets/img/logo_pnp.png" alt="PNP" class="h-8 w-8 object-contain shrink-0 hidden sm:block" onerror="this.classList.add('hidden')" />
            <img src="./assets/img/logo_fis.png" alt="FIS" class="h-8 w-8 object-contain shrink-0 hidden sm:block dark:bg-white/90 dark:rounded-lg dark:p-0.5" onerror="this.classList.add('hidden')" />
            <div class="min-w-0">
              <h1 class="text-base sm:text-lg font-semibold truncate">${titulo}</h1>
              <p class="text-xs text-neutral-500 truncate">Sistema de Denuncias Policiales (SIDPOL) - MININTER</p>
            </div>
          </div>
          <div class="flex items-center gap-2 shrink-0">
            <span id="estado_precarga" class="hidden xl:inline text-[11px] text-neutral-400"></span>
            <div id="grupo_botones_exportar" class="inline-flex rounded-xl border border-neutral-200 dark:border-neutral-700 bg-neutral-50 dark:bg-neutral-800 p-0.5">
              <button id="btn_exportar_pdf" type="button" class="px-2 py-1 text-[11px] font-semibold rounded-lg hover:bg-white dark:hover:bg-neutral-700">PDF</button>
              <button id="btn_exportar_xlsx" type="button" class="px-2 py-1 text-[11px] font-semibold rounded-lg hover:bg-white dark:hover:bg-neutral-700">Excel</button>
              <button id="btn_exportar_csv" type="button" class="px-2 py-1 text-[11px] font-semibold rounded-lg hover:bg-white dark:hover:bg-neutral-700">CSV</button>
            </div>
            <button id="btn_cambiar_tema" type="button" class="px-2.5 py-1.5 text-xs font-medium rounded-xl border border-neutral-200 dark:border-neutral-700 bg-white dark:bg-neutral-800">${esTemaOscuro() ? 'Claro' : 'Oscuro'}</button>
            <a id="enlace_api_docs" href="${docsUrl}" target="_blank" class="hidden sm:inline-flex px-3 py-1.5 text-xs font-medium rounded-xl border border-neutral-200 dark:border-neutral-700 bg-white dark:bg-neutral-800 hover:bg-neutral-50 dark:hover:bg-neutral-700">API Docs</a>
          </div>
        </header>
        <main id="main_contenedor" class="flex-1 p-4 sm:p-6 pb-20 space-y-5 overflow-x-clip"></main>
      </div>
    </div>

    <button id="btn_flotante_chatbot" type="button" class="fixed bottom-5 right-5 z-40 inline-flex items-center gap-2 px-4 py-2.5 rounded-full bg-emerald-800 dark:bg-emerald-600 text-white text-xs font-semibold shadow-xl hover:bg-emerald-700">
      <svg class="w-4 h-4 shrink-0" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z"/></svg>
      <span>Asistente IA</span>
    </button>
    <section id="panel_chatbot" class="fixed bottom-20 right-4 sm:right-5 z-50 hidden w-[calc(100vw-2rem)] sm:w-[440px] max-h-[78vh] flex-col rounded-2xl border border-neutral-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 shadow-2xl overflow-hidden">
      <div class="px-4 py-3 border-b border-neutral-200 dark:border-neutral-800 bg-neutral-50 dark:bg-neutral-800/80 flex items-center justify-between gap-2">
        <span class="text-xs font-bold truncate">Asistente Chatbot - SIDPOL</span>
        <div class="flex items-center gap-1.5 shrink-0">
          <button id="btn_limpiar_chat" type="button" class="px-2.5 py-1 text-[11px] font-medium rounded-lg border border-neutral-200 dark:border-neutral-700 hover:bg-white dark:hover:bg-neutral-700">Limpiar</button>
          <button id="btn_cerrar_chat" type="button" class="p-1.5 rounded-lg text-neutral-500 hover:bg-neutral-200/70 dark:hover:bg-neutral-700" aria-label="Cerrar">&times;</button>
        </div>
      </div>
      <div id="chat_mensajes" class="flex-1 overflow-y-auto p-4 space-y-3 text-xs"></div>
      <div id="chat_sugerencias" class="px-4 pb-2 flex flex-wrap gap-1.5"></div>
      <form id="form_chatbot" class="p-3 border-t border-neutral-200 dark:border-neutral-800 bg-neutral-50/70 dark:bg-neutral-900 flex items-end gap-2">
        <textarea id="input_chatbot" rows="1" placeholder="Pregunta sobre SIDPOL..." class="flex-1 resize-none rounded-xl border border-neutral-200 dark:border-neutral-700 bg-white dark:bg-neutral-800 px-3 py-2 text-xs outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-600/20 max-h-28"></textarea>
        <button id="btn_enviar_chat" type="submit" class="px-3.5 py-2 rounded-xl bg-emerald-800 hover:bg-emerald-700 text-white text-xs font-semibold shrink-0 disabled:opacity-50">Enviar</button>
      </form>
    </section>
  `;

  document.body.className =
    'bg-neutral-100 dark:bg-neutral-950 text-neutral-900 dark:text-neutral-100 antialiased transition-colors duration-300';
  document.body.prepend(shell);
  document.body.classList.add('sidpol-shell');
  if (contenidoActual) {
    document.getElementById('main_contenedor').appendChild(contenidoActual);
  }
  if (window.__PDF_CONFIG__ && contenidoActual) {
    contenidoActual.style.transition = 'none';
  }
  if (window.__PDF_CONFIG__) {
    document.documentElement.classList.remove('dark');
    [
      'barra_lateral',
      'btn_abrir_menu',
      'grupo_botones_exportar',
      'btn_cambiar_tema',
      'estado_precarga',
      'enlace_api_docs',
      'btn_flotante_chatbot',
      'panel_chatbot',
    ].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.style.setProperty('display', 'none', 'important');
    });
  }
  return true;
}

function agregarBurbujaChat(rol, txt, herramientas = []) {
  const cont = document.getElementById('chat_mensajes');
  if (!cont) return;
  const fila = document.createElement('div');
  fila.className = rol === 'user' ? 'flex justify-end' : 'flex justify-start';
  const b = document.createElement('div');
  if (rol === 'user') {
    b.className =
      'max-w-[85%] rounded-2xl rounded-br-sm px-3.5 py-2.5 bg-emerald-800 text-white font-medium whitespace-pre-wrap';
    b.textContent = txt;
  } else {
    b.className =
      'max-w-[95%] rounded-2xl rounded-bl-sm px-3.5 py-2.5 bg-neutral-50 dark:bg-neutral-800/80 border border-neutral-200 dark:border-neutral-700 space-y-1';
    b.innerHTML = renderizarMarkdownSeguro(txt);
    if (herramientas.length > 0) {
      const p = document.createElement('div');
      p.className =
        'mt-2 pt-1.5 border-t border-neutral-200/70 dark:border-neutral-700/70 flex flex-wrap gap-1';
      p.innerHTML = herramientas
        .map(
          (h) =>
            `<span class="px-1.5 py-0.5 rounded bg-emerald-100 dark:bg-emerald-500/20 text-emerald-800 dark:text-emerald-300 text-[10px] font-medium">${escaparHtml(h)}</span>`
        )
        .join('');
      b.appendChild(p);
    }
  }
  fila.appendChild(b);
  cont.appendChild(fila);
  cont.scrollTop = cont.scrollHeight;
}

function mostrarEscribiendoChat() {
  const cont = document.getElementById('chat_mensajes');
  if (!cont) return null;
  const fila = document.createElement('div');
  fila.className = 'flex justify-start';
  fila.innerHTML =
    '<div class="rounded-2xl rounded-bl-sm px-3.5 py-2.5 bg-neutral-50 dark:bg-neutral-800 border border-neutral-200 dark:border-neutral-700 flex items-center gap-1.5"><span class="w-1.5 h-1.5 rounded-full bg-emerald-600 animate-bounce"></span><span class="w-1.5 h-1.5 rounded-full bg-emerald-600 animate-bounce [animation-delay:120ms]"></span><span class="w-1.5 h-1.5 rounded-full bg-emerald-600 animate-bounce [animation-delay:240ms]"></span></div>';
  cont.appendChild(fila);
  cont.scrollTop = cont.scrollHeight;
  return fila;
}

async function enviarChatbot(pregunta) {
  const q = (pregunta || '').trim();
  if (!q) return;
  const inp = document.getElementById('input_chatbot');
  const btnEnviar = document.getElementById('btn_enviar_chat');
  const sug = document.getElementById('chat_sugerencias');
  if (sug) sug.classList.add('hidden');

  agregarBurbujaChat('user', q);
  if (inp) {
    inp.value = '';
    inp.style.height = 'auto';
  }
  if (btnEnviar) btnEnviar.disabled = true;

  const wait = mostrarEscribiendoChat();
  try {
    const resp = await apiFetch('/api/chatbot', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        pregunta: q,
        vista_actual: document.body.getAttribute('data-vista') || '',
        historial: historialChatbot,
      }),
    });
    const data = await resp.json();
    if (wait) wait.remove();
    const rtxt = data.respuesta || 'No puedo realizar ello';
    agregarBurbujaChat('model', rtxt, data.herramientas || []);
    historialChatbot.push({ rol: 'user', texto: q }, { rol: 'model', texto: rtxt });
  } catch (e) {
    if (wait) wait.remove();
    agregarBurbujaChat('model', 'No se pudo conectar con el servidor del asistente.');
  } finally {
    if (btnEnviar) btnEnviar.disabled = false;
    if (inp) inp.focus();
  }
}

document.addEventListener('DOMContentLoaded', () => {
  if (!montarShellAplicacion()) return;
  sincronizarPaleta();

  document.querySelectorAll('select').forEach((s) => {
    if (!s.dataset.buscInit) {
      s.dataset.buscInit = '1';
      construirSelectorBuscable(s);
    }
  });
  document.addEventListener('click', () => cerrarSelectoresBuscables(null));
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') cerrarSelectoresBuscables(null);
  });

  document.getElementById('btn_salir').onclick = cerrarSesionLocal;
  document.getElementById('btn_cambiar_tema').onclick = () => {
    const velo = document.getElementById('velo_tema');
    if (velo) {
      velo.classList.remove('opacity-0');
      velo.classList.add('opacity-100');
    }
    setTimeout(() => {
      const act = document.documentElement.classList.toggle('dark');
      localStorage.setItem('sidpol_tema_oscuro', act ? '1' : '0');
      document.getElementById('btn_cambiar_tema').textContent = act ? 'Claro' : 'Oscuro';
      sincronizarPaleta();
      document.dispatchEvent(new Event('cambioTema'));
      setTimeout(() => {
        if (velo) {
          velo.classList.remove('opacity-100');
          velo.classList.add('opacity-0');
        }
      }, 140);
    }, 140);
  };

  const bl = document.getElementById('barra_lateral');
  const fm = document.getElementById('fondo_menu');
  document.getElementById('btn_abrir_menu').onclick = () => {
    bl.classList.remove('-translate-x-full');
    fm.classList.remove('hidden');
  };
  document.getElementById('btn_cerrar_menu').onclick = () => {
    bl.classList.add('-translate-x-full');
    fm.classList.add('hidden');
  };
  fm.onclick = () => {
    bl.classList.add('-translate-x-full');
    fm.classList.add('hidden');
  };

  document.querySelectorAll('a.enlace_vista').forEach((enlace) => {
    enlace.addEventListener('click', (e) => {
      bl.classList.add('-translate-x-full');
      fm.classList.add('hidden');
      if (!e.ctrlKey && !e.metaKey && !e.shiftKey) mostrarCargando('Cargando vista...');
    });
  });

  const btnRec = document.getElementById('btn_recargar_datos');
  if (btnRec) {
    btnRec.onclick = async () => {
      mostrarCargando('Actualizando Data Mart...');
      try {
        await apiFetch('/api/recargar', { method: 'POST' });
        limpiarCacheNavegador();
        window.location.reload();
      } finally {
        ocultarCargando(true);
      }
    };
  }

  document.getElementById('btn_exportar_pdf').onclick = () => descargarExportacion('pdf');
  document.getElementById('btn_exportar_xlsx').onclick = () => descargarExportacion('xlsx');
  document.getElementById('btn_exportar_csv').onclick = () => descargarExportacion('csv');

  const panelChat = document.getElementById('panel_chatbot');
  const msgCont = document.getElementById('chat_mensajes');
  const sugCont = document.getElementById('chat_sugerencias');
  const inpChat = document.getElementById('input_chatbot');

  function renderSug() {
    const pick = [...SUGERENCIAS_SIDPOL].sort(() => Math.random() - 0.5).slice(0, 4);
    sugCont.innerHTML = '';
    pick.forEach((t) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className =
        'px-2.5 py-1 rounded-full text-[11px] bg-neutral-100 dark:bg-neutral-800 border border-neutral-200 dark:border-neutral-700 hover:border-emerald-600 text-left';
      b.textContent = t;
      b.onclick = () => enviarChatbot(t);
      sugCont.appendChild(b);
    });
    sugCont.classList.remove('hidden');
  }

  function bienvenida() {
    if (msgCont.children.length === 0) {
      agregarBurbujaChat(
        'model',
        '¡Bienvenid@! Puedes hacerme preguntas sobre las denuncias policiales **SIDPOL** (2018 - 2026), operaciones **OLAP**, simulaciones **LightGBM**, pronósticos **Holt-Winters**, anomalías y consultas **SQL**. Recuerda que este es un modelo de IA y puede cometer errores, por lo que se recomienda siempre verificar la información proporcionada.'
      );
    }
  }

  document.getElementById('btn_flotante_chatbot').onclick = () => {
    const oc = panelChat.classList.contains('hidden');
    panelChat.classList.toggle('hidden', !oc);
    panelChat.classList.toggle('flex', oc);
    if (oc) {
      bienvenida();
      renderSug();
      if (inpChat) inpChat.focus();
    }
  };
  document.getElementById('btn_cerrar_chat').onclick = () => {
    panelChat.classList.add('hidden');
    panelChat.classList.remove('flex');
  };
  document.getElementById('btn_limpiar_chat').onclick = () => {
    historialChatbot.length = 0;
    msgCont.innerHTML = '';
    bienvenida();
    renderSug();
  };

  if (inpChat) {
    inpChat.addEventListener('input', () => {
      inpChat.style.height = 'auto';
      inpChat.style.height = Math.min(112, inpChat.scrollHeight) + 'px';
    });
    inpChat.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        enviarChatbot(inpChat.value);
      }
    });
  }
  document.getElementById('form_chatbot').onsubmit = (e) => {
    e.preventDefault();
    enviarChatbot(inpChat.value);
  };

  setTimeout(() => {
    domListo = true;
    intentarRevelarVista();
  }, 0);
  setTimeout(() => {
    domListo = true;
    vistaInicialRevelada = true;
    document.body.classList.add('sidpol-shell', 'sidpol-listo');
  }, 4500);
  setTimeout(() => {
    precargarReportesIniciales();
  }, 400);
});
