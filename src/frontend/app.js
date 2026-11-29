// Frontend del sistema de riesgo de incendios. Consume la API a través del balanceador (mismo origen).
const API = "/api/v1";
const COLORES = { BAJO: "#15803d", MEDIO: "#ca8a04", ALTO: "#ea580c", EXTREMO: "#991b1b" };
const ORDEN = ["BAJO", "MEDIO", "ALTO", "EXTREMO"];
let token = sessionStorage.getItem("token");
let rol = sessionStorage.getItem("rol");
let mapa, marcadores = {};

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...hijos) => {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...hijos);
  return e;
};

async function api(ruta, opciones = {}) {
  const resp = await fetch(API + ruta, {
    ...opciones,
    headers: { ...(opciones.headers || {}), Authorization: `Bearer ${token}` },
  });
  if (resp.status === 401) { cerrarSesion(); throw new Error("Sesión expirada: vuelva a ingresar"); }
  const datos = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const det = Array.isArray(datos.detail) ? "Datos fuera de rango: revise los valores ingresados" : datos.detail;
    throw new Error(det || `Error ${resp.status}`);
  }
  return datos;
}

$("form-login").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("error-login").textContent = "";
  const cuerpo = new URLSearchParams({ username: $("usuario").value, password: $("clave").value });
  const resp = await fetch(`${API}/auth/login`, { method: "POST", body: cuerpo });
  const datos = await resp.json().catch(() => ({}));
  if (resp.status === 429) { $("error-login").textContent = "Demasiados intentos. Espere un minuto."; return; }
  if (!resp.ok) { $("error-login").textContent = datos.detail || "Error de autenticación"; return; }
  token = datos.access_token; rol = datos.rol;
  sessionStorage.setItem("token", token); sessionStorage.setItem("rol", rol);
  iniciar();
});

function cerrarSesion() {
  sessionStorage.clear(); token = null;
  $("app").hidden = true; $("login").hidden = false; $("sesion").textContent = ""; $("btn-salir").hidden = true;
}
$("btn-salir").addEventListener("click", cerrarSesion);
$("manual").addEventListener("change", () => { $("vars").hidden = !$("manual").checked; });

$("btn-consultar").addEventListener("click", async () => {
  const cuerpo = { comuna: $("comuna").value };
  if ($("manual").checked) {
    cuerpo.variables = {
      temperatura: +$("temperatura").value, humedad: +$("humedad").value,
      viento: +$("viento").value, dias_sin_lluvia: parseInt($("dias").value, 10),
    };
  }
  $("btn-consultar").disabled = true;
  $("resultado").replaceChildren(el("p", { textContent: "Calculando…" }));
  try {
    const d = await api("/riesgo", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo),
    });
    mostrarResultado(d);
    pintar(d.comuna, d.nivel);
    cargarHistorial(); cargarResumen();
    if (rol === "admin") setTimeout(cargarAlertas, 800);
  } catch (err) {
    $("resultado").replaceChildren(el("p", { className: "error", textContent: err.message }));
  } finally { $("btn-consultar").disabled = false; }
});

function mostrarResultado(d) {
  const v = d.variables;
  const cabecera = el("p", {},
    el("span", { className: `nivel ${d.nivel}`, textContent: d.nivel }),
    ` en ${d.comuna} · confianza ${Math.round(d.confianza * 100)} %`);
  const reco = el("p", { className: "recomendacion", textContent: `Recomendación: ${d.recomendacion}` });

  const probs = el("div", { className: "barras" });
  ORDEN.forEach((n) => probs.append(barra(n, d.probabilidades[n] || 0, `${Math.round((d.probabilidades[n] || 0) * 100)} %`)));

  const factores = el("ol", { className: "factores" });
  d.explicacion.slice(0, 4).forEach((c) => {
    factores.append(el("li", { className: c.contribucion >= 0 ? "sube" : "baja", textContent: c.texto }));
  });

  const datos = el("small", {
    textContent: `${v.temperatura} °C · ${v.humedad} % HR · ${v.viento} km/h · ${v.dias_sin_lluvia} días sin lluvia · ` +
      `NDVI ${v.ndvi} · pendiente ${v.pendiente}° · fuente clima: ${d.fuente_clima} · ` +
      `modelo ${d.modelo_version} (${d.backend_modelo}) · atendido por ${d.instancia_api}`,
  });
  $("resultado").replaceChildren(cabecera, reco, el("h3", { textContent: "Probabilidad por nivel" }), probs,
    el("h3", { textContent: "¿Por qué este resultado?" }), factores, datos);
}

function barra(etiqueta, valor, texto) {
  const relleno = el("span", { className: `relleno ${etiqueta}` });
  relleno.style.width = `${Math.max(2, valor * 100)}%`;
  return el("div", { className: "fila" }, el("span", { className: "etq", textContent: etiqueta }),
    el("span", { className: "pista" }, relleno), el("span", { className: "val", textContent: texto }));
}

function pintar(comuna, nivel) {
  const m = marcadores[comuna];
  if (m) { m.setStyle({ color: COLORES[nivel], fillColor: COLORES[nivel] }); m.bindPopup(`${comuna}: ${nivel}`).openPopup(); }
}

async function cargarHistorial() {
  const datos = await api("/consultas?limite=10");
  $("historial").replaceChildren(...datos.map((c) => el("li", {},
    el("span", { className: `nivel mini ${c.nivel}`, textContent: c.nivel }),
    ` ${c.comuna} · ${new Date(c.creado_en).toLocaleString("es-CL")} (${c.usuario})`)));
}

async function cargarAlertas() {
  const datos = await api("/alertas?limite=10");
  $("alertas").replaceChildren(...(datos.length ? datos.map((a) =>
    el("li", { textContent: `${new Date(a.creado_en).toLocaleString("es-CL")} · ${a.mensaje}` }))
    : [el("li", { textContent: "Sin alertas registradas" })]));
}

async function cargarResumen() {
  const r = await api("/resumen");
  $("kpi-consultas").textContent = r.totales.consultas;
  $("kpi-alertas").textContent = r.totales.alertas;
  $("kpi-extremo").textContent = r.distribucion_24h.EXTREMO || 0;
  const total = Object.values(r.distribucion_24h).reduce((a, b) => a + b, 0) || 1;
  $("distribucion").replaceChildren(...ORDEN.map((n) =>
    barra(n, (r.distribucion_24h[n] || 0) / total, `${r.distribucion_24h[n] || 0}`)));
  r.ultimo_por_comuna.forEach((u) => {
    const m = marcadores[u.comuna];
    if (m) m.setStyle({ color: COLORES[u.nivel], fillColor: COLORES[u.nivel] }).bindTooltip(`${u.comuna}: ${u.nivel}`);
  });
}

async function cargarModelo() {
  try {
    const m = await api("/modelo");
    const filas = ORDEN.map((n) => el("tr", {}, el("td", { textContent: n }),
      el("td", { textContent: m.por_clase[n].precision.toFixed(2) }),
      el("td", { textContent: m.por_clase[n].recall.toFixed(2) }),
      el("td", { textContent: m.por_clase[n].f1.toFixed(2) })));
    const tabla = el("table", {}, el("tr", {}, ...["Nivel", "Precision", "Recall", "F1"].map((t) => el("th", { textContent: t }))), ...filas);
    $("modelo").replaceChildren(
      el("p", { textContent: `${m.algoritmo} · versión ${m.version} · backend: ${m.backend}` }),
      el("p", { textContent: `Accuracy ${m.accuracy} · F1 macro ${m.f1_macro} · validación cruzada F1 ${m.validacion_cruzada_f1_macro.media} ± ${m.validacion_cruzada_f1_macro.desviacion}` }),
      tabla,
      el("small", { textContent: `Dataset SINTÉTICO (${m.dataset.filas} filas) basado en la regla 30-30-30 de CONAF. Apoya la decisión; no reemplaza el juicio experto.` }));
  } catch (err) { $("modelo").textContent = err.message; }
}

async function iniciar() {
  $("login").hidden = true; $("app").hidden = false; $("btn-salir").hidden = false;
  $("sesion").textContent = `Rol: ${rol}`;
  $("panel-alertas").hidden = rol !== "admin";
  if (!mapa) {
    mapa = L.map("mapa").setView([-33.05, -71.3], 9);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18, attribution: "© OpenStreetMap",
    }).addTo(mapa);
  }
  const comunas = await api("/comunas");
  $("comuna").replaceChildren(...comunas.map((c) => new Option(c.nombre, c.nombre)));
  comunas.forEach((c) => {
    if (marcadores[c.nombre]) return;
    marcadores[c.nombre] = L.circleMarker([c.lat, c.lon], { radius: 11, color: "#555", fillOpacity: 0.75 })
      .addTo(mapa).bindTooltip(c.nombre)
      .on("click", () => { $("comuna").value = c.nombre; });
  });
  cargarHistorial(); cargarResumen(); cargarModelo();
  if (rol === "admin") cargarAlertas();
}

if (token) iniciar().catch(cerrarSesion);
