import { API_URL, apiFetch, obtenerToken, guardarToken, borrarToken } from "./api.js";

const $ = (id) => document.getElementById(id);
let usuario = null;
let modoRegistro = false;
let funcionActiva = null;
let seleccionados = new Set();
let temporizador;
let temporizadorAsientos;
let adminEdicion = null;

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
    const contenedor = $("usuarios-admin");
    contenedor.replaceChildren();
    usuarios.forEach((usuarioAdmin) => {
      const fila = crearFilaAdmin(
        usuarioAdmin.nombre_completo,
        `${usuarioAdmin.correo} · ${usuarioAdmin.rol} · ${usuarioAdmin.activo ? "Activo" : "Inactivo"}`,
        [crearBotonAdmin("Editar", () => editarUsuario(usuarioAdmin))]
      );
      contenedor.append(fila);
    });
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

    const contenedor = $("peliculas-admin");
    contenedor.replaceChildren();
    peliculas.forEach((pelicula) => {
      const botones = [
        crearBotonAdmin("Editar", () => editarPelicula(pelicula)),
        crearBotonAdmin("Eliminar", () => eliminarPelicula(pelicula), true),
      ];
      contenedor.append(crearFilaAdmin(
        pelicula.titulo,
        `${pelicula.genero} · ${pelicula.duracion_min} min · ${pelicula.disponible ? "Disponible" : "No disponible"}`,
        botones
      ));
    });
  } catch (error) {
    mostrarAviso(error.message);
  }
}

async function cargarFuncionesAdmin() {
  try {
    const funciones = await apiFetch("/api/funciones");
    const contenedor = $("funciones-admin");
    contenedor.replaceChildren();
    funciones.forEach((funcion) => {
      const disponibles = Object.values(funcion.asientos)
        .filter((asiento) => asiento.estado === "disponible").length;
      const botones = [];
      if (funcion.estado === "activa") {
        botones.push(crearBotonAdmin("Editar", () => editarFuncion(funcion)));
        botones.push(crearBotonAdmin("Cancelar", () => cancelarFuncion(funcion), true));
      }
      contenedor.append(crearFilaAdmin(
        funcion.pelicula?.titulo || "Película",
        `${funcion.sala} · ${new Date(funcion.fecha_hora).toLocaleString()} · $${funcion.precio} · ${disponibles} asientos · ${funcion.estado}`,
        botones
      ));
    });
  } catch (error) {
    mostrarAviso(error.message);
  }
}

function crearFilaAdmin(titulo, detalle, botones) {
  const fila = document.createElement("article");
  fila.className = "fila-admin";
  const informacion = document.createElement("div");
  const encabezado = document.createElement("strong");
  encabezado.textContent = titulo;
  const descripcion = document.createElement("p");
  descripcion.textContent = detalle;
  informacion.append(encabezado, descripcion);
  const acciones = document.createElement("div");
  acciones.className = "acciones-admin";
  botones.forEach((boton) => acciones.append(boton));
  fila.append(informacion, acciones);
  return fila;
}

function crearBotonAdmin(texto, accion, peligro = false) {
  const boton = document.createElement("button");
  boton.type = "button";
  boton.className = `boton pequeno${peligro ? " peligro" : " secundario"}`;
  boton.textContent = texto;
  boton.addEventListener("click", accion);
  return boton;
}

function campoAdmin(etiqueta, nombre, valor, tipo = "text", opciones = {}) {
  const label = document.createElement("label");
  label.className = "campo-admin";
  label.append(document.createTextNode(etiqueta));
  let control;
  if (tipo === "textarea") {
    control = document.createElement("textarea");
    control.value = valor ?? "";
  } else if (tipo === "select") {
    control = document.createElement("select");
    opciones.valores.forEach(([texto, value]) => {
      control.add(new Option(texto, value));
    });
    control.value = valor;
  } else {
    control = document.createElement("input");
    control.type = tipo;
    if (tipo === "checkbox") control.checked = Boolean(valor);
    else control.value = valor ?? "";
  }
  control.name = nombre;
  if (opciones.required) control.required = true;
  if (opciones.min !== undefined) control.min = opciones.min;
  if (opciones.max !== undefined) control.max = opciones.max;
  if (opciones.maxlength !== undefined) control.maxLength = opciones.maxlength;
  label.append(control);
  return label;
}

function mostrarEditorAdmin(tipo, registro, campos) {
  adminEdicion = { tipo, id: registro.id };
  $("titulo-dialogo-admin").textContent = `Editar ${tipo}`;
  const contenedor = $("campos-dialogo-admin");
  contenedor.replaceChildren(...campos);
  $("dialogo-admin").showModal();
}

function editarPelicula(pelicula) {
  mostrarEditorAdmin("película", pelicula, [
    campoAdmin("Título", "titulo", pelicula.titulo, "text", { required: true, maxlength: 150 }),
    campoAdmin("Género", "genero", pelicula.genero, "text", { required: true }),
    campoAdmin("Duración (min)", "duracion_min", pelicula.duracion_min, "number", { required: true, min: 1, max: 600 }),
    campoAdmin("Clasificación", "clasificacion", pelicula.clasificacion, "text", { required: true }),
    campoAdmin("Descripción", "descripcion", pelicula.descripcion, "textarea", { required: true }),
    campoAdmin("Fecha de estreno", "fecha_estreno", String(pelicula.fecha_estreno).slice(0, 10), "date", { required: true }),
    campoAdmin("Disponible en cartelera", "disponible", pelicula.disponible, "checkbox"),
  ]);
}

function editarFuncion(funcion) {
  const fechaLocal = new Date(funcion.fecha_hora);
  fechaLocal.setMinutes(fechaLocal.getMinutes() - fechaLocal.getTimezoneOffset());
  mostrarEditorAdmin("función", funcion, [
    campoAdmin("Sala", "sala", funcion.sala, "text", { required: true }),
    campoAdmin("Fecha y hora", "fecha_hora", fechaLocal.toISOString().slice(0, 16), "datetime-local", { required: true }),
    campoAdmin("Precio", "precio", funcion.precio, "number", { required: true, min: 0 }),
  ]);
}

function editarUsuario(usuarioAdmin) {
  mostrarEditorAdmin("usuario", usuarioAdmin, [
    campoAdmin("Nombre completo", "nombre_completo", usuarioAdmin.nombre_completo, "text", { required: true }),
    campoAdmin("Correo", "correo", usuarioAdmin.correo, "email", { required: true }),
    campoAdmin("Géneros preferidos (separados por coma)", "generos_preferidos", usuarioAdmin.generos_preferidos.join(", ")),
    campoAdmin("Rol", "rol", usuarioAdmin.rol, "select", {
      valores: [["Cliente", "cliente"], ["Administrador", "admin"]],
    }),
    campoAdmin("Cuenta activa", "activo", usuarioAdmin.activo, "checkbox"),
    campoAdmin("Nueva contraseña (opcional)", "password", "", "password"),
  ]);
}

async function eliminarPelicula(pelicula) {
  if (!window.confirm(`¿Eliminar "${pelicula.titulo}"? Esta acción no se puede deshacer.`)) return;
  try {
    await apiFetch(`/api/peliculas/${pelicula.id}`, { metodo: "DELETE" });
    mostrarAviso("Película eliminada.");
    await cargarPeliculas();
    await Promise.all([cargarPeliculasAdmin(), cargarFuncionesAdmin()]);
  } catch (error) {
    mostrarAviso(error.message);
  }
}

async function cancelarFuncion(funcion) {
  if (!window.confirm(`¿Cancelar la función de "${funcion.pelicula?.titulo || "la película"}"?`)) return;
  try {
    await apiFetch(`/api/funciones/${funcion.id}/cancelar`, { metodo: "POST" });
    mostrarAviso("Función cancelada.");
    await cargarFuncionesAdmin();
  } catch (error) {
    mostrarAviso(error.message);
  }
}

async function guardarEdicionAdmin(evento) {
  evento.preventDefault();
  const form = evento.currentTarget;
  const datos = Object.fromEntries(new FormData(form));
  const checkbox = form.querySelector('input[type="checkbox"]');
  if (checkbox) datos[checkbox.name] = checkbox.checked;
  try {
    let ruta = "";
    if (adminEdicion.tipo === "película") {
      datos.duracion_min = Number(datos.duracion_min);
      ruta = `/api/peliculas/${adminEdicion.id}`;
    } else if (adminEdicion.tipo === "función") {
      datos.precio = Number(datos.precio);
      datos.fecha_hora = new Date(datos.fecha_hora).toISOString();
      ruta = `/api/funciones/${adminEdicion.id}`;
    } else {
      datos.generos_preferidos = String(datos.generos_preferidos || "")
        .split(",").map((genero) => genero.trim()).filter(Boolean);
      if (!datos.password) delete datos.password;
      ruta = `/api/usuarios/${adminEdicion.id}`;
    }

    await apiFetch(ruta, { metodo: "PATCH", cuerpo: datos });
    $("dialogo-admin").close();
    mostrarAviso(`${adminEdicion.tipo[0].toUpperCase()}${adminEdicion.tipo.slice(1)} actualizado.`);
    await Promise.all([
      cargarPeliculas(),
      cargarPeliculasAdmin(),
      cargarFuncionesAdmin(),
      cargarUsuariosAdmin(),
    ]);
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
  datos.fecha_hora = new Date(datos.fecha_hora).toISOString();
  try {
    await apiFetch("/api/funciones", { metodo: "POST", cuerpo: datos });
    formulario.reset();
    mostrarAviso("Función creada.");
    await cargarFuncionesAdmin();
  } catch (error) {
    mostrarAviso(error.message);
  }
}

document.querySelectorAll(".boton-nav").forEach((boton) => boton.addEventListener("click", () => {
  cambiarVista(boton.dataset.vista);
  if (boton.dataset.vista === "compras") cargarCompras();
  if (boton.dataset.vista === "admin") {
    Promise.all([cargarUsuariosAdmin(), cargarPeliculasAdmin(), cargarFuncionesAdmin()]);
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
$("form-admin").addEventListener("submit", guardarEdicionAdmin);
$("cancelar-dialogo-admin").addEventListener("click", () => $("dialogo-admin").close());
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
