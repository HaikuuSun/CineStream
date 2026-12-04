// Cliente HTTP único del frontend. Todas las vistas llaman al backend a
// través de apiFetch; aquí no hay lógica de negocio ni acceso a la BD.

export const API_URL = window.CINE_API_URL || "http://127.0.0.1:8000";

const CLAVE_TOKEN = "cine_token";

export function guardarToken(token) {
  try { localStorage.setItem(CLAVE_TOKEN, token); } catch { /* almacenamiento no disponible */ }
}

export function obtenerToken() {
  try { return localStorage.getItem(CLAVE_TOKEN); } catch { return null; }
}

export function borrarToken() {
  try { localStorage.removeItem(CLAVE_TOKEN); } catch { /* nada */ }
}

function mensajeDeError(datos, estado) {
  const detalle = datos && datos.detail;
  if (typeof detalle === "string") return detalle;
  if (Array.isArray(detalle)) {
    // Errores de validación de Pydantic (422)
    return detalle
      .map((e) => String(e.msg || "").replace(/^Value error, /, ""))
      .filter(Boolean)
      .join(" · ");
  }
  return `Error ${estado} al comunicarse con el servidor.`;
}

export async function apiFetch(ruta, { metodo = "GET", cuerpo, auth = true } = {}) {
  const cabeceras = { Accept: "application/json" };
  if (cuerpo !== undefined) cabeceras["Content-Type"] = "application/json";
  const token = auth ? obtenerToken() : null;
  if (token) cabeceras.Authorization = `Bearer ${token}`;

  let respuesta;
  try {
    respuesta = await fetch(`${API_URL}${ruta}`, {
      method: metodo,
      headers: cabeceras,
      body: cuerpo !== undefined ? JSON.stringify(cuerpo) : undefined,
    });
  } catch {
    throw new Error("No se pudo conectar con el servidor. ¿Está corriendo el backend?");
  }

  let datos = null;
  try { datos = await respuesta.json(); } catch { /* respuesta sin cuerpo */ }

  if (!respuesta.ok) throw new Error(mensajeDeError(datos, respuesta.status));
  return datos;
}
