"""CU-005 — API de la adjudicación: borrador, confirmación, información para SAP y .eml, y el
correo a los proveedores no elegidos y el ZIP con las ofertas recibidas."""

import io
from datetime import date

from flask import current_app, send_file
from flask_openapi3 import APIBlueprint, Tag
from pydantic import BaseModel

from app.api.errores import ERRORES_DESCARGA, RespuestaError, respuesta_error
from app.api.necesidades import (
    ERRORES_ESTADO,
    SalidaNecesidad,
    _a_dict,
    _enviar_archivo,
    _iso,
    _no_existe,
    _raiz_archivos,
    _sesion,
)
from app.api.tipos import ConsultaIdioma, Id, Idioma
from app.modelos.necesidades import Necesidad
from app.servicios import adjudicacion, no_seleccion, reparto, zip_ofertas

bp = APIBlueprint(
    "adjudicacion", __name__, url_prefix="/api", abp_tags=[Tag(name="Adjudicación y SAP (CU-005)")]
)


class RutaNecesidad(BaseModel):
    id: Id


class RutaOferta(BaseModel):
    id: Id
    oferta_id: Id


class EntradaBorrador(BaseModel):
    oferta_id: Id


class EntradaAdjudicacion(BaseModel):
    peticionario_id: Id
    oferta_id: Id
    descripcion_inversion: str
    cuerpo_correo: str


class FilaSap(BaseModel):
    short_text: str
    quantity_requested: str
    valuation_price: str
    delivery_date: str
    requisitioner: str


class CorreoAdjudicacion(BaseModel):
    para: str
    asunto: str
    cuerpo: str
    idioma: Idioma


class SalidaBorrador(BaseModel):
    moneda: str | None
    texto_sap_fijo: str
    descripcion_inversion: str
    tabla_sap: list[FilaSap]
    correo: CorreoAdjudicacion
    bloqueos: list[str]
    avisos: list[str]


class SalidaSap(BaseModel):
    moneda: str | None
    proveedor: str
    texto_sap: str
    tabla_sap: list[FilaSap]
    fecha_entrega_inicial: date | None


@bp.post(
    "/necesidades/<int:id>/adjudicacion/borrador",
    responses={200: SalidaBorrador, **ERRORES_ESTADO},
)
def borrador_adjudicacion(path: RutaNecesidad, body: EntradaBorrador, query: ConsultaIdioma):
    """Prepara el texto y la tabla para SAP y el correo al adjudicatario (no guarda nada). Con
    `idioma=en`, el correo en inglés (pestaña «Inglés»); lo de SAP, siempre en español."""
    with _sesion() as sesion:
        datos = adjudicacion.borrador(
            sesion, current_app.config["REMATE"], path.id, body.oferta_id, query.idioma
        )
        if datos is None:
            return _no_existe()
        return datos


@bp.post(
    "/necesidades/<int:id>/adjudicacion",
    responses={200: SalidaNecesidad, **ERRORES_ESTADO},
)
def adjudicar(path: RutaNecesidad, body: EntradaAdjudicacion):
    """Confirma la adjudicación: genera el .eml y pasa a «Pendiente solicitud SAP»."""
    with _sesion() as sesion:
        necesidad = adjudicacion.adjudicar(
            sesion,
            _raiz_archivos(),
            path.id,
            peticionario_id=body.peticionario_id,
            oferta_id=body.oferta_id,
            descripcion_inversion=body.descripcion_inversion,
            cuerpo_correo=body.cuerpo_correo,
        )
        if necesidad is None:
            return _no_existe()
        current_app.logger.info("Necesidad %s adjudicada", necesidad.codigo)
        return _a_dict(necesidad)


@bp.get("/necesidades/<int:id>/sap", responses={200: SalidaSap, 404: RespuestaError})
def informacion_sap(path: RutaNecesidad):
    """Texto y tabla para copiar en SAP, con sus formatos exactos."""
    with _sesion() as sesion:
        necesidad = sesion.get(Necesidad, path.id)
        if necesidad is None:
            return _no_existe()
        datos = adjudicacion.informacion_sap(necesidad)
        if datos is None:
            return respuesta_error(404, "no_encontrado", "La necesidad aún no está adjudicada.")
        return {**datos, "fecha_entrega_inicial": _iso(datos["fecha_entrega_inicial"])}


@bp.get("/necesidades/<int:id>/adjudicacion.eml", responses=ERRORES_DESCARGA)
def descargar_adjudicacion(path: RutaNecesidad):
    """Descarga (o vuelve a descargar) el .eml al proveedor adjudicatario."""
    with _sesion() as sesion:
        necesidad = sesion.get(Necesidad, path.id)
        correo = necesidad.ultimo_adjunto("adjudicacion") if necesidad else None
        if correo is None:
            return respuesta_error(404, "no_encontrado", "No hay correo de adjudicación.")
        return _enviar_archivo(correo)


@bp.get("/necesidades/<int:id>/ofertas.zip", responses={**ERRORES_DESCARGA, 410: RespuestaError})
def descargar_ofertas(path: RutaNecesidad):
    """Todas las ofertas recibidas en un ZIP, una carpeta por proveedor, para adjuntarlas en SAP.
    En una parte de un reparto, las de la original. Lo que ya no está va en
    «ARCHIVOS QUE FALTAN.txt»; `410` si no queda ningún archivo."""
    with _sesion() as sesion:
        necesidad = sesion.get(Necesidad, path.id)
        if necesidad is None:
            return _no_existe()
        lista = zip_ofertas.recibidos(sesion, necesidad)
        if not lista:
            return respuesta_error(404, "no_encontrado", "No hay ofertas recibidas.")
        archivo = zip_ofertas.armar(_raiz_archivos(), lista)
        if archivo is None:
            return respuesta_error(
                410,
                "archivo_caducado",
                "Los archivos de las ofertas ya no están en ReMate: búscalos en Outlook.",
            )
        codigo = (necesidad.origen or necesidad).codigo
        return send_file(
            archivo,
            mimetype="application/zip",
            as_attachment=True,
            download_name=f"{codigo} ofertas.zip",
        )


class ParteDelReparto(BaseModel):
    oferta_id: Id
    linea_ids: list[Id]


class EntradaReparto(BaseModel):
    peticionario_id: Id | None = None
    partes: list[ParteDelReparto]


@bp.post(
    "/necesidades/<int:id>/reparto",
    responses={200: SalidaNecesidad, **ERRORES_ESTADO},
)
def repartir(path: RutaNecesidad, body: EntradaReparto):
    """ADR 0017 — Reparte la necesidad entre varios proveedores: una necesidad hija por
    proveedor, «En evaluación», con una copia revisada de su oferta solo con esas líneas; la
    original pasa a «Repartida». Devuelve la original con sus `partes` y `avisos` (por ejemplo,
    un importe que no era la suma de las líneas)."""
    partes = [reparto.Parte(p.oferta_id, p.linea_ids) for p in body.partes]
    with _sesion() as sesion:
        resultado = reparto.repartir(sesion, path.id, partes, body.peticionario_id)
        if resultado is None:
            return _no_existe()
        necesidad, avisos = resultado
        current_app.logger.info(
            "Necesidad %s repartida en %s partes", necesidad.codigo, len(necesidad.partes)
        )
        return {**_a_dict(necesidad), "avisos": avisos}


class SalidaNoSeleccion(BaseModel):
    para: str
    asunto: str
    cuerpo: str
    idioma: Idioma
    motivos: list[str]
    avisos: list[str]
    con_ia: bool


class EntradaNoSeleccion(BaseModel):
    cuerpo: str


def _oferta_no_existe():
    return respuesta_error(404, "no_encontrado", "La necesidad o la oferta no existe.")


@bp.post(
    "/necesidades/<int:id>/ofertas/<int:oferta_id>/no-seleccion/borrador",
    responses={200: SalidaNoSeleccion, **ERRORES_ESTADO},
)
def borrador_no_seleccion(path: RutaOferta, query: ConsultaIdioma):
    """Correo propuesto a un proveedor cuya oferta no se eligió: por qué, solo en precio (en %) y
    entrega (en días). Lo redacta la IA con los motivos calculados. No guarda nada. `409` si la
    necesidad no está adjudicada o está cancelada; `400` si es la oferta elegida. `idioma`: el
    de la pestaña del correo; sin él, el del proveedor."""
    with _sesion() as sesion:
        datos = no_seleccion.borrador(
            sesion, current_app.config["REMATE"], path.id, path.oferta_id, query.idioma
        )
        if datos is None:
            return _oferta_no_existe()
        return datos


@bp.post(
    "/necesidades/<int:id>/ofertas/<int:oferta_id>/no-seleccion",
    responses={200: None, **ERRORES_ESTADO},
)
def generar_no_seleccion(path: RutaOferta, body: EntradaNoSeleccion):
    """Descarga el `.eml` con el cuerpo revisado (con `X-Unsent`, al proveedor y al remitente de
    la oferta si es de su empresa, con el asunto común). No se guarda."""
    with _sesion() as sesion:
        generado = no_seleccion.generar(sesion, path.id, path.oferta_id, body.cuerpo)
        if generado is None:
            return _oferta_no_existe()
        nombre, contenido = generado
        return send_file(
            io.BytesIO(contenido),
            mimetype="message/rfc822",
            as_attachment=True,
            download_name=nombre,
        )
