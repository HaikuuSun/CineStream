from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from bson import ObjectId
from pymongo import ReturnDocument
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from config.database import get_db
from models import CompraRequest, bson_a_json, documento_transaccion
from utils.auth import usuario_actual

router = APIRouter(prefix="/api/compras", tags=["Compras"])


@router.post("", status_code=status.HTTP_201_CREATED)
def comprar(datos: CompraRequest, usuario: dict = Depends(usuario_actual)):
    db = get_db()
    funcion_oid = ObjectId(datos.funcion_id)
    funcion = db["funciones"].find_one({"_id": funcion_oid})
    if funcion is None:
        raise HTTPException(status_code=404, detail="Función no encontrada.")
    if funcion.get("estado") != "activa":
        raise HTTPException(status_code=409, detail="La función no está activa.")

    for asiento in datos.asientos:
        actual = funcion["asientos"].get(asiento)
        if actual is None:
            raise HTTPException(status_code=409, detail=f"El asiento {asiento} no existe.")
        if actual.get("estado") != "disponible":
            raise HTTPException(status_code=409, detail=f"El asiento {asiento} no está disponible.")

    filtro = {"_id": funcion_oid, "estado": "activa"}
    cambios = {}
    for asiento in datos.asientos:
        filtro[f"asientos.{asiento}.estado"] = "disponible"
        cambios[f"asientos.{asiento}.estado"] = "ocupado"

    funcion_actualizada = db["funciones"].find_one_and_update(
        filtro,
        {"$set": cambios},
        return_document=ReturnDocument.AFTER,
    )
    if funcion_actualizada is None:
        raise HTTPException(
            status_code=409,
            detail="Uno o más asientos dejaron de estar disponibles.",
        )

    transaccion = documento_transaccion(
        usuario["_id"],
        funcion_oid,
        funcion["pelicula_id"],
        datos.asientos,
        funcion["precio"],
    )
    try:
        resultado = db["transacciones"].insert_one(transaccion)
    except Exception:
        db["funciones"].update_one(
            {"_id": funcion_oid},
            {"$set": {f"asientos.{asiento}.estado": "disponible" for asiento in datos.asientos}},
        )
        raise HTTPException(status_code=503, detail="No se pudo registrar el pago.") from None

    transaccion["_id"] = resultado.inserted_id
    return bson_a_json(transaccion)


@router.get("/mis-compras")
def mis_compras(usuario: dict = Depends(usuario_actual)):
    cursor = get_db()["transacciones"].find({"usuario_id": usuario["_id"]}).sort("fecha", -1)
    transacciones = []
    for compra in cursor:
        item = bson_a_json(compra)
        pelicula = get_db()["peliculas"].find_one(
            {"_id": compra["pelicula_id"]},
            {"titulo": 1},
        )
        funcion = get_db()["funciones"].find_one(
            {"_id": compra["funcion_id"]},
            {"sala": 1, "fecha_hora": 1},
        )
        item["pelicula"] = bson_a_json(pelicula) if pelicula else None
        item["funcion"] = bson_a_json(funcion) if funcion else None
        transacciones.append(item)
    return transacciones


@router.get("/{compra_id}/recibo")
def descargar_recibo(compra_id: str, usuario: dict = Depends(usuario_actual)):
    try:
        oid = ObjectId(compra_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Compra no encontrada.") from None
    db = get_db()
    compra = db["transacciones"].find_one({
        "_id": oid,
        "usuario_id": usuario["_id"],
    })
    if compra is None:
        raise HTTPException(status_code=404, detail="Compra no encontrada.")

    pelicula = db["peliculas"].find_one({"_id": compra["pelicula_id"]})
    funcion = db["funciones"].find_one({"_id": compra["funcion_id"]})
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=letter)
    pdf.setTitle(f"Recibo {compra['codigo_compra']}")

    ancho, alto = letter
    rojo = colors.HexColor("#E50914")
    rojo_oscuro = colors.HexColor("#A80710")
    gris = colors.HexColor("#F3F4F6")
    gris_texto = colors.HexColor("#69707D")
    negro = colors.HexColor("#17171B")

    # Encabezado de marca
    pdf.setFillColor(negro)
    pdf.rect(0, alto - 112, ancho, 112, fill=1, stroke=0)
    pdf.setFillColor(rojo)
    pdf.rect(0, alto - 116, ancho, 4, fill=1, stroke=0)
    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 24)
    pdf.drawString(48, alto - 66, "CINESTREAM")
    pdf.setFont("Helvetica", 11)
    pdf.drawString(48, alto - 88, "COMPROBANTE DE COMPRA")

    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 9)
    pdf.drawRightString(ancho - 48, alto - 58, "DOCUMENTO")
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawRightString(ancho - 48, alto - 76, compra["codigo_compra"])
    pdf.setFont("Helvetica", 9)
    pdf.drawRightString(ancho - 48, alto - 91, "Estado: PAGADA")

    # Fecha y datos del cliente
    y_base = alto - 175
    pdf.setFillColor(gris)
    pdf.roundRect(48, y_base - 68, ancho - 96, 86, 8, fill=1, stroke=0)

    pdf.setFillColor(gris_texto)
    pdf.setFont("Helvetica-Bold", 8)
    pdf.drawString(68, y_base - 2, "DATOS DEL CLIENTE")
    pdf.drawString(340, y_base - 2, "INFORMACIÓN DE COMPRA")

    pdf.setFillColor(negro)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(68, y_base - 24, usuario["nombre_completo"])
    pdf.setFont("Helvetica", 9)
    pdf.drawString(68, y_base - 42, usuario["correo"])
    pdf.drawString(68, y_base - 58, f"Documento cliente: {str(usuario['_id'])}")

    fecha_compra = compra["fecha"].strftime("%d/%m/%Y %I:%M %p")
    pdf.setFont("Helvetica-Bold", 9)
    pdf.drawString(340, y_base - 24, f"Fecha: {fecha_compra}")
    pdf.setFont("Helvetica", 9)
    pdf.drawString(340, y_base - 42, f"Transacción: {str(compra['_id'])}")
    pdf.drawString(340, y_base - 58, f"Cantidad: {compra['cantidad']} entrada(s)")

    # Datos de la función
    y_seccion = y_base - 118
    pdf.setFillColor(negro)
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(48, y_seccion + 18, "DETALLE DE LA FUNCIÓN")

    pdf.setFillColor(gris)
    pdf.roundRect(48, y_seccion - 58, ancho - 96, 62, 8, fill=1, stroke=0)
    pdf.setFillColor(gris_texto)
    pdf.setFont("Helvetica-Bold", 8)
    pdf.drawString(68, y_seccion - 14, "PELÍCULA")
    pdf.drawString(330, y_seccion - 14, "SALA")
    pdf.drawString(430, y_seccion - 14, "FECHA Y HORA")

    titulo_pelicula = pelicula["titulo"] if pelicula else "No disponible"
    titulo_pelicula = (titulo_pelicula[:30] + "…") if len(titulo_pelicula) > 31 else titulo_pelicula
    fecha_funcion = (
        funcion["fecha_hora"].strftime("%d/%m/%Y %I:%M %p")
        if funcion and funcion.get("fecha_hora")
        else "No disponible"
    )
    pdf.setFillColor(negro)
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(68, y_seccion - 36, titulo_pelicula)
    pdf.drawString(330, y_seccion - 36, funcion["sala"] if funcion else "No disponible")
    pdf.drawString(430, y_seccion - 36, fecha_funcion)

    # Tabla de entradas
    y_tabla = y_seccion - 108
    pdf.setFillColor(rojo)
    pdf.rect(48, y_tabla, ancho - 96, 28, fill=1, stroke=0)
    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 9)
    pdf.drawString(68, y_tabla + 9, "CONCEPTO")
    pdf.drawString(360, y_tabla + 9, "CANT.")
    pdf.drawRightString(ancho - 68, y_tabla + 9, "IMPORTE")

    pdf.setFillColor(colors.white)
    pdf.rect(48, y_tabla - 42, ancho - 96, 42, fill=1, stroke=0)
    pdf.setStrokeColor(colors.HexColor("#E5E7EB"))
    pdf.line(48, y_tabla - 42, ancho - 48, y_tabla - 42)
    pdf.setFillColor(negro)
    pdf.setFont("Helvetica", 9)
    pdf.drawString(68, y_tabla - 23, f"Entrada general - Asientos {', '.join(compra['asientos'])}")
    pdf.drawString(360, y_tabla - 23, str(compra["cantidad"]))
    pdf.setFont("Helvetica-Bold", 9)
    pdf.drawRightString(
        ancho - 68,
        y_tabla - 23,
        f"${compra['total']:,.2f}",
    )

    # Totales
    y_totales = y_tabla - 90
    pdf.setFillColor(gris)
    pdf.roundRect(ancho - 230, y_totales - 62, 182, 66, 8, fill=1, stroke=0)
    pdf.setFillColor(gris_texto)
    pdf.setFont("Helvetica", 9)
    pdf.drawString(ancho - 210, y_totales - 14, "Subtotal")
    pdf.drawString(ancho - 210, y_totales - 32, "Pago")
    pdf.setFillColor(negro)
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(ancho - 210, y_totales - 52, "TOTAL")
    pdf.setFont("Helvetica", 9)
    pdf.drawRightString(ancho - 68, y_totales - 14, f"${compra['total']:,.2f}")
    pdf.drawRightString(ancho - 68, y_totales - 32, "Confirmado")
    pdf.setFont("Helvetica-Bold", 12)
    pdf.setFillColor(rojo_oscuro)
    pdf.drawRightString(ancho - 68, y_totales - 52, f"${compra['total']:,.2f}")

    # Pie y sello visual
    pdf.setFillColor(colors.white)
    pdf.roundRect(48, 48, ancho - 96, 72, 8, fill=1, stroke=0)
    pdf.setStrokeColor(colors.HexColor("#D1D5DB"))
    pdf.roundRect(48, 48, ancho - 96, 72, 8, fill=0, stroke=1)
    pdf.setFillColor(rojo)
    pdf.circle(82, 84, 22, fill=1, stroke=0)
    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 8)
    pdf.drawCentredString(82, 81, "PAGADO")
    pdf.setFillColor(negro)
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(118, 96, "Gracias por tu compra")
    pdf.setFillColor(gris_texto)
    pdf.setFont("Helvetica", 8)
    pdf.drawString(118, 78, "Presenta este comprobante al ingreso a la sala.")
    pdf.drawString(118, 64, "Conserva tu código de compra para cualquier aclaración.")
    pdf.setFillColor(negro)
    pdf.setFont("Helvetica-Bold", 8)
    pdf.drawRightString(ancho - 68, 64, compra["codigo_compra"])

    pdf.save()
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=recibo-{compra['codigo_compra']}.pdf"},
    )
