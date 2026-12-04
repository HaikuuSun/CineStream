import { API_URL, apiFetch, obtenerToken, guardarToken, borrarToken } from "./api.js";

const $ = (id) => document.getElementById(id);
let usuario = null;
let modoRegistro = false;
let funcionActiva = null;
let seleccionados = new Set();
let temporizador;
let temporizadorAsientos;

function mostrarAviso(texto = "") {
  $("aviso").textContent = texto;
  $("aviso").classList.toggle("oculto", !texto);
}

function marcar(elemento, texto, clase) {
  elemento.textContent = texto;
  elemento.className = `chip ${clase}`;
}

function cambiarVista(nombre) {
  document.querySelectorAll(".vista").forEach((vista) => vista.classList.add("oculto"));
  $(`vista-${nombre}`)?.classList.remove("oculto");
  document.querySelectorAll(".boton-nav").forEach((boton) => boton.classList.toggle("activo", boton.dataset.vista === nombre));
}

async function cargarUsuario() {
  if (!obtenerToken()) {
    usuario = null;
    $("usuario-actual").textContent = "";
    $("boton-autenticacion").textContent = "Ingresar";
    $("nav-compras").hidden = false;
    $("nav-admin").hidden = true;
    return;
  }
  try {
    usuario = await apiFetch("/api/usuarios/perfil");
    $("usuario-actual").textContent = usuario.nombre_completo;
    $("boton-autenticacion").textContent = "Salir";
    $("nav-admin").hidden = usuario.rol !== "admin";
  } catch {
    borrarToken();
    usuario = null;
  }
}

async function comprobarEstado() {
  try {
    const respuesta = await fetch(`${API_URL}/api/salud`);
    const datos = await respuesta.json();
    marcar($("estado-api"), "API: conectada", "ok");
    if (datos.base_datos?.estado !== "ok") mostrarAviso(datos.base_datos?.detalle || "Base de datos sin conexión.");
  } catch {
    marcar($("estado-api"), "API: sin conexión", "error");
  }
}

async function cargarFunciones(peliculaId) {
  try {
    return await apiFetch(`/api/funciones?pelicula_id=${encodeURIComponent(peliculaId)}`, { auth: false });
  } catch (error) {
    mostrarAviso(error.message);
    return [];
  }
}

function crearTarjeta(pelicula) {
  const tarjeta = document.createElement("article");
  tarjeta.className = "tarjeta";
  const etiqueta = document.createElement("span");
  etiqueta.className = "etiqueta";
  etiqueta.textContent = pelicula.clasificacion;
  const titulo = document.createElement("h3");
  titulo.textContent = pelicula.titulo;
  const meta = document.createElement("div");
  meta.className = "meta";
  meta.textContent = `${pelicula.genero} · ${pelicula.duracion_min} min`;
  const descripcion = document.createElement("p");
  descripcion.textContent = pelicula.descripcion;
  const boton = document.createElement("button");
  boton.className = "boton";
  boton.textContent = "Ver funciones";
  boton.addEventListener("click", () => mostrarFunciones(pelicula));
  tarjeta.append(etiqueta, titulo, meta, descripcion, boton);
  return tarjeta;
}

async function cargarPeliculas(busqueda = "") {
  try {
    const ruta = busqueda ? `/api/peliculas?q=${encodeURIComponent(busqueda)}` : "/api/peliculas";
    const peliculas = await apiFetch(ruta, { auth: false });
    $("peliculas").replaceChildren(...peliculas.map(crearTarjeta));
    $("vacio").classList.toggle("oculto", peliculas.length > 0);
  } catch (error) {
    $("peliculas").replaceChildren();
    mostrarAviso(error.message);
  }
}

async function mostrarFunciones(pelicula) {
  const funciones = (await cargarFunciones(pelicula.id)).filter((f) => f.estado === "activa");
  if (!funciones.length) {
    mostrarAviso(`No hay funciones disponibles para ${pelicula.titulo}.`);
    return;
  }
  const opciones = funciones.map((f) => {
    const disponibles = Object.values(f.asientos).filter((a) => a.estado === "disponible").length;
    return `${new Date(f.fecha_hora).toLocaleString()} — ${f.sala} — ${disponibles} asientos — $${f.precio}`;
  }).join("\n");
  const indice = funciones.length === 1 ? 0 : Number(window.prompt(`Funciones:\n${opciones}\n\nEscribe el número de función (1-${funciones.length})`, "1")) - 1;
  if (!Number.isInteger(indice) || indice < 0 || indice >= funciones.length) return;
  await abrirFuncion(funciones[indice]);
}

async function abrirFuncion(funcion) {
  clearInterval(temporizadorAsientos);
  funcionActiva = funcion;
  seleccionados = new Set();
  try {
    funcionActiva = await apiFetch(`/api/funciones/${funcion.id}`, { auth: false });
  } catch (error) {
    mostrarAviso(error.message);
    return;
  }
  if (!obtenerToken()) {
    mostrarDialogoAuth(true);
    return;
  }
  $("titulo-funcion").textContent = `${funcionActiva.pelicula?.titulo || "Función"} · ${new Date(funcionActiva.fecha_hora).toLocaleString()}`;
  dibujarAsientos();
  temporizadorAsientos = setInterval(async () => {
    if (!$("dialogo-funcion").open) return;
    try {
      funcionActiva = await apiFetch(`/api/funciones/${funcionActiva.id}`, { auth: false });
      seleccionados = new Set([...seleccionados].filter((asiento) =>
        funcionActiva.asientos[asiento]?.estado === "disponible"
      ));
      dibujarAsientos();
    } catch {
      // Mantiene el último mapa si la API falla temporalmente.
    }
  }, 5000);
  $("dialogo-funcion").showModal();
}

function dibujarAsientos() {
  const mapa = $("mapa-asientos");
  mapa.replaceChildren();
  for (const [etiqueta, asiento] of Object.entries(funcionActiva.asientos)) {
    const boton = document.createElement("button");
    boton.type = "button";
    boton.textContent = etiqueta;
    boton.className = `asiento ${asiento.estado}${seleccionados.has(etiqueta) ? " seleccionado" : ""}`;
    if (asiento.estado === "disponible") {
      boton.addEventListener("click", () => {
        if (seleccionados.has(etiqueta)) seleccionados.delete(etiqueta);
        else if (seleccionados.size < 10) seleccionados.add(etiqueta);
        else mostrarAviso("Máximo 10 asientos por compra.");
        dibujarAsientos();
      });
    } else {
      boton.disabled = true;
    }
    mapa.append(boton);
  }
}

async function comprar() {
  if (!seleccionados.size) {
    mostrarAviso("Selecciona al menos un asiento.");
    return;
  }
  try {
    const compra = await apiFetch("/api/compras", {
      metodo: "POST",
      cuerpo: { funcion_id: funcionActiva.id, asientos: [...seleccionados] },
    });
    mostrarAviso(`Compra realizada: ${compra.codigo_compra}`);
    $("dialogo-funcion").close();
    cambiarVista("compras");
    await cargarCompras();
  } catch (error) {
    mostrarAviso(error.message);
    funcionActiva = await apiFetch(`/api/funciones/${funcionActiva.id}`, { auth: false });
    dibujarAsientos();
  }
}

function mostrarDialogoAuth(registro = false) {
  modoRegistro = registro;
  $("titulo-auth").textContent = registro ? "Crear cuenta" : "Ingresar";
  $("cambiar-auth").textContent = registro ? "Ya tengo cuenta" : "Crear cuenta";
  for (const name of ["nombre_completo", "generos_preferidos"]) {
    $("form-auth").elements[name].hidden = !registro;
  }
  $("dialogo-autenticacion").showModal();
}

async function enviarAuth(evento) {
  evento.preventDefault();
  const formulario = evento.currentTarget;
  const form = new FormData(formulario);
  try {
    let respuesta;
    if (modoRegistro) {
      respuesta = await apiFetch("/api/usuarios/registro", {
        metodo: "POST",
        auth: false,
        cuerpo: {
          nombre_completo: form.get("nombre_completo"),
          correo: form.get("correo"),
          password: form.get("password"),
          generos_preferidos: String(form.get("generos_preferidos") || "").split(",").map((v) => v.trim()).filter(Boolean),
        },
      });
    } else {
      respuesta = await apiFetch("/api/usuarios/login", {
        metodo: "POST",
        auth: false,
        cuerpo: { correo: form.get("correo"), password: form.get("password") },
      });
    }
    guardarToken(respuesta.token);
    usuario = respuesta.usuario;
    $("dialogo-autenticacion").close();
    await cargarUsuario();
    mostrarAviso("");
  } catch (error) {
    mostrarAviso(error.message);
  }
}

async function cargarCompras() {
  if (!obtenerToken()) {
    mostrarDialogoAuth(false);
    return;
  }
  try {
    const compras = await apiFetch("/api/compras/mis-compras");
    $("compras").replaceChildren();
    if (!compras.length) {
      $("compras").innerHTML = '<p class="texto-suave">Aún no tienes compras.</p>';
      return;
    }
    compras.forEach((compra) => {
      const tarjeta = document.createElement("article");
      tarjeta.className = "compra";
      tarjeta.innerHTML = `
        <strong>${compra.codigo_compra}</strong>
        <p>${compra.pelicula?.titulo || "Película"} · ${compra.asientos.join(", ")}</p>
        <p>Estado: ${compra.estado} · Total: $${Number(compra.total).toLocaleString()}</p>`;
      const enlace = document.createElement("a");
      enlace.href = "#";
      enlace.textContent = "Descargar recibo";
      enlace.className = "boton";
      enlace.addEventListener("click", async (evento) => {
        evento.preventDefault();
        try {
          const respuesta = await fetch(`${API_URL}/api/compras/${compra.id}/recibo`, {
            headers: { Authorization: `Bearer ${obtenerToken()}` },
          });
          if (!respuesta.ok) throw new Error("No se pudo descargar el recibo.");
          const blob = await respuesta.blob();
          const url = URL.createObjectURL(blob);
          const descarga = document.createElement("a");
          descarga.href = url;
          descarga.download = `recibo-${compra.codigo_compra}.pdf`;
          descarga.click();
          URL.revokeObjectURL(url);
        } catch (error) {
          mostrarAviso(error.message);
        }
      });
      tarjeta.append(enlace);
      $("compras").append(tarjeta);
    });
  } catch (error) {
    mostrarAviso(error.message);
  }
}

async function cargarUsuariosAdmin() {
  try {
    const usuarios = await apiFetch("/api/usuarios");
    $("usuarios-admin").innerHTML = usuarios.map((u) =>
      `<p><strong>${u.nombre_completo}</strong><br>${u.correo} · ${u.rol} · ${u.activo ? "Activo" : "Inactivo"}</p>`
    ).join("");
  } catch (error) {
    mostrarAviso(error.message);
  }
}

async function cargarPeliculasAdmin() {
  try {
    const peliculas = await apiFetch("/api/peliculas?solo_disponibles=false");
    const selector = $("selector-peliculas");
    selector.replaceChildren(new Option("Selecciona una película", ""));
    peliculas.forEach((pelicula) => {
      selector.add(new Option(pelicula.titulo, pelicula.id));
    });
  } catch (error) {
    mostrarAviso(error.message);
  }
}

async function crearPelicula(evento) {
  evento.preventDefault();
  const formulario = evento.currentTarget;
  const datos = Object.fromEntries(new FormData(formulario));
  datos.duracion_min = Number(datos.duracion_min);
  try {
    await apiFetch("/api/peliculas", { metodo: "POST", cuerpo: datos });
    formulario.reset();
    mostrarAviso("Película creada.");
    await cargarPeliculas();
    await cargarPeliculasAdmin();
  } catch (error) {
    mostrarAviso(error.message);
  }
}

async function crearFuncion(evento) {
  evento.preventDefault();
  const formulario = evento.currentTarget;
  const datos = Object.fromEntries(new FormData(formulario));
  datos.precio = Number(datos.precio);
  datos.total_asientos = Number(datos.total_asientos);
  datos.asientos_por_fila = Number(datos.asientos_por_fila);
  try {
    await apiFetch("/api/funciones", { metodo: "POST", cuerpo: datos });
    formulario.reset();
    mostrarAviso("Función creada.");
  } catch (error) {
    mostrarAviso(error.message);
  }
}

document.querySelectorAll(".boton-nav").forEach((boton) => boton.addEventListener("click", () => {
  cambiarVista(boton.dataset.vista);
  if (boton.dataset.vista === "compras") cargarCompras();
  if (boton.dataset.vista === "admin") {
    cargarUsuariosAdmin();
    cargarPeliculasAdmin();
  }
}));

$("boton-autenticacion").addEventListener("click", () => {
  if (obtenerToken()) {
    borrarToken();
    usuario = null;
    location.reload();
  } else mostrarDialogoAuth(false);
});
$("cambiar-auth").addEventListener("click", () => {
  const nuevo = !modoRegistro;
  mostrarDialogoAuth(nuevo);
  $("form-auth").elements["nombre_completo"].value = "";
  $("form-auth").elements["generos_preferidos"].value = "";
});
$("form-auth").addEventListener("submit", enviarAuth);
$("cerrar-funcion").addEventListener("click", () => {
  clearInterval(temporizadorAsientos);
  $("dialogo-funcion").close();
});
$("comprar-asientos").addEventListener("click", comprar);
$("form-pelicula").addEventListener("submit", crearPelicula);
$("form-funcion").addEventListener("submit", crearFuncion);
$("buscador").addEventListener("input", (evento) => {
  clearTimeout(temporizador);
  temporizador = setTimeout(() => cargarPeliculas(evento.target.value.trim()), 300);
});

comprobarEstado();
await cargarUsuario();
await cargarPeliculas();
