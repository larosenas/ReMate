"""CU-001 y CU-002 — API de necesidades: crear, consultar, adjuntos y solicitud de ofertas."""

from datetime import date, datetime
from pathlib import PurePath

from flask import current_app, request, send_file
from flask_openapi3 import APIBlueprint, FileStorage, Tag
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import object_session

from app import fechas
from app.api.errores import ERRORES_DESCARGA, RespuestaError, respuesta_error
from app.api.tipos import ConsultaIdioma, Id, Idioma, texto_decimal
from app.integraciones import archivos
from app.integraciones.archivos import ArchivoDemasiadoGrande
from app.servicios import (
    adjudicacion,
    avisos_pedido_sap,
    historico,
    necesidades,
    reparto,
    solicitudes,
    vista_previa,
)
from app.servicios.listas import clave_orden
from app.servicios.necesidades import (
    ArchivoSubido,
    DemasiadasNecesidades,
)

bp = APIBlueprint("necesidades", __name__, url_prefix="/api", abp_tags=[Tag(name="Necesidades")])


class FormularioNecesidad(BaseModel):
    titulo: str
    proyecto: str
    peticionario_id: Id
    descripcion: str
    adjuntos: list[FileStorage] = []

    # flask-openapi3 intenta leer cada campo del formulario como JSON («2026» → número);
    # aquí se acepta cualquier valor y la vista usa el texto tal cual llega.
    @field_validator("titulo", "proyecto", "descripcion", mode="before")
    @classmethod
    def _como_texto(cls, valor):
        return valor if valor is None else str(valor)


class EntradaDatos(BaseModel):
    titulo: str
    proyecto: str
    peticionario_id: Id
    descripcion: str


class EntradaCancelacion(BaseModel):
    peticionario_id: Id
    motivo: str


class EntradaPedidoEnSap(BaseModel):
    peticionario_id: Id
    fecha_entrega_prevista: date | None = None


class FormularioAdjuntos(BaseModel):
    adjuntos: list[FileStorage] = []
    # Obligatorio después de pedir ofertas (quién los añade va al historial).
    peticionario_id: Id | None = None


class RutaNecesidad(BaseModel):
    id: Id


class RutaAdjunto(BaseModel):
    id: Id
    adjunto_id: Id


class ConsultaAdjunto(BaseModel):
    # Abrirlo en el navegador si sabe mostrarlo sin riesgo (`SE_ABREN`); si no, se descarga.
    abrir: bool = False


class EntradaBorrador(BaseModel):
    adjunto_ids: list[Id] = []


class EntradaSolicitud(BaseModel):
    peticionario_id: Id
    proveedor_ids: list[Id]
    adjunto_ids: list[Id] = []
    cuerpo: str
    # Obligatorio con menos de 3 proveedores; va al texto para SAP.
    motivo_pocos_proveedores: str | None = None


class EntradaAmpliacion(BaseModel):
    """Pedir oferta a más proveedores después de la primera solicitud."""

    peticionario_id: Id
    proveedor_ids: list[Id]
    adjunto_ids: list[Id] = []
    cuerpo: str


class EntradaDescripcion(BaseModel):
    """Cambiar la descripción después de pedir ofertas."""

    descripcion: str
    peticionario_id: Id


class PeticionarioResumen(BaseModel):
    id: int
    nombre_completo: str


class ProveedorResumen(BaseModel):
    id: int
    nombre: str
    email: str


class SalidaAdjunto(BaseModel):
    id: int
    nombre_archivo: str
    tipo_mime: str
    tamano: int
    # ADR 0014: el archivo se borró por antigüedad; la descarga responde 410.
    caducado: bool = False


class SalidaCambioEstado(BaseModel):
    estado_anterior: str | None
    estado_nuevo: str
    peticionario: PeticionarioResumen
    cambiado_en: datetime


class SalidaCambioPeticionario(BaseModel):
    peticionario_anterior: PeticionarioResumen
    peticionario_nuevo: PeticionarioResumen
    cambiado_en: datetime


class SalidaCambioDatos(BaseModel):
    """Un cambio hecho después de pedir ofertas, para el historial."""

    # descripcion, adjuntos o proveedores
    que: str
    # Los adjuntos o los proveedores añadidos (separados por comas); en la descripción, null.
    detalle: str | None
    peticionario: PeticionarioResumen
    cambiado_en: datetime


class ResumenNecesidad(BaseModel):
    id: int
    codigo: str
    titulo: str
    proyecto: str
    estado: str
    estado_texto: str
    peticionario: PeticionarioResumen
    creada_en: datetime
    fecha_entrega_prevista: date | None
    # CU-010: proveedor de la oferta adjudicada (para filtrar el panel por proveedor).
    proveedor_adjudicado: ProveedorResumen | None
    # Cuándo pasó al estado actual (último cambio de estado).
    estado_desde: datetime | None
    # ADR 0017: en una repartida con todas sus partes cerradas,
    # «entregado» o «cancelada» (se ve como una sola necesidad cerrada); si no, null.
    reparto_cerrado: str | None = None
    # En una repartida: los códigos y los proveedores de sus partes, para buscarla y filtrarla.
    codigos_partes: list[str] = []
    proveedores_reparto: list[ProveedorResumen] = []


class SalidaRetraso(BaseModel):
    fecha_anterior: date
    fecha_nueva: date
    motivo: str
    peticionario: PeticionarioResumen
    registrado_en: datetime
    # Llegó el día previsto o antes: el retraso avisado no se cumplió (CU-010).
    sin_efecto: bool


class LineaDeLaParte(BaseModel):
    descripcion: str
    cantidad: str


class NecesidadEnlazada(BaseModel):
    """ADR 0017: la original de una parte, o una de las partes de una repartida."""

    id: int
    codigo: str
    estado: str
    estado_texto: str
    # Solo en las partes: el proveedor de su oferta (el id, para compararlo: el nombre se puede
    # repetir).
    proveedor: str | None = None
    proveedor_id: int | None = None
    # Solo en las partes, para contar en la original cómo se repartió.
    lineas: list[LineaDeLaParte] = []
    importe_sin_iva: str | None = None
    moneda: str | None = None
    numero_pedido_sap: str | None = None
    fecha_entrega_prevista: date | None = None
    fecha_entrega_real: date | None = None


class SalidaNecesidad(ResumenNecesidad):
    descripcion: str
    motivo_cancelacion: str | None
    # Por qué se pidieron ofertas a menos de 3 proveedores.
    motivo_pocos_proveedores: str | None
    adjuntos: list[SalidaAdjunto]
    historial: list[SalidaCambioEstado]
    # CU-003: pasó a otro peticionario al dar de baja al anterior.
    cambios_peticionario: list[SalidaCambioPeticionario]
    cambios_datos: list[SalidaCambioDatos] = []
    # Todos los .eml de solicitud de ofertas: el primero y los de pedir a más proveedores.
    solicitudes_eml: list[SalidaAdjunto] = []
    proveedores_solicitados: list[ProveedorResumen]
    solicitud_eml: SalidaAdjunto | None
    oferta_adjudicada_id: int | None
    fecha_entrega_inicial: date | None
    fecha_entrega_prevista: date | None
    # La oferta adjudicada dio un plazo («3 semanas») y no una fecha; la fecha que se propone al
    # meter el pedido en SAP se cuenta desde hoy (CU-006).
    plazo_entrega_relativo: str | None
    fecha_entrega_propuesta: date | None
    adjudicacion_eml: SalidaAdjunto | None
    # CU-007: número de pedido (opcional), el pedido oficial y el .eml al proveedor.
    numero_pedido_sap: str | None
    pedido_sap: SalidaAdjunto | None
    pedido_sap_eml: SalidaAdjunto | None
    # CU-008: retrasos (del más antiguo al más reciente) y fecha en que llegó el pedido.
    retrasos: list[SalidaRetraso]
    fecha_entrega_real: date | None
    # Comentario opcional de la entrega (por ejemplo, «llegó el paquete destrozado»).
    comentario_entrega: str | None
    # CU-009: cuándo se envió el recordatorio de la fecha prevista actual.
    recordatorio_enviado_en: datetime | None
    # Último aviso a los avisados del pedido SAP (vacío = sin enviar todavía).
    aviso_pedido_sap_en: datetime | None
    # La necesidad repartida de la que sale (si es una parte) y sus partes (si está repartida),
    # ADR 0017.
    origen: NecesidadEnlazada | None = None
    partes: list[NecesidadEnlazada] = []
    # Solo al confirmar el paso 5, si no se ha podido enviar el aviso; también al repartir.
    avisos: list[str] = []


class SalidaBorrador(BaseModel):
    asunto: str
    cuerpo: str
    idioma: Idioma
    avisos: list[str]
    con_ia: bool


def _sesion():
    return current_app.extensions["remate.sesiones"]()


def _raiz_archivos():
    return current_app.config["REMATE"].archivos_dir


def _iso(valor):
    """Fecha o fecha y hora en formato ISO; None si no hay."""
    return valor.isoformat() if valor else None


def _peticionario(p) -> dict:
    return {"id": p.id, "nombre_completo": p.nombre_completo}


def _proveedor(p) -> dict:
    return {"id": p.id, "nombre": p.nombre, "email": p.email}


def _adjunto(a) -> dict:
    return {
        "id": a.id,
        "nombre_archivo": a.nombre_archivo,
        "tipo_mime": a.tipo_mime,
        "tamano": a.tamano,
        "caducado": a.caducado_en is not None,
    }


def _resumen(n, estado_desde: datetime | None, ofertas_partes: dict | None = None) -> dict:
    """`ofertas_partes`: {id de la parte: su oferta}, ya cargadas para todo el panel; sin él, se
    cargan las de esta necesidad."""
    if ofertas_partes is None:
        ofertas_partes = reparto.ofertas_de_las_partes(object_session(n), n.partes)
    # A un proveedor cuya parte se canceló no se le compró nada.
    proveedores_reparto = [
        ofertas_partes[p.id].proveedor
        for p in n.partes
        if p.estado != "cancelada" and p.id in ofertas_partes
    ]
    # Una repartida cerrada lo está desde que se cerró su última parte.
    estado_desde = reparto.cerrada_desde(n) or estado_desde
    return {
        "id": n.id,
        "codigo": n.codigo,
        "titulo": n.titulo,
        "proyecto": n.proyecto,
        "estado": n.estado,
        "estado_texto": reparto.texto_estado(n),
        "reparto_cerrado": reparto.cierre(n),
        "codigos_partes": [p.codigo for p in n.partes],
        "proveedores_reparto": [_proveedor(p) for p in proveedores_reparto],
        "peticionario": _peticionario(n.peticionario),
        "creada_en": n.creada_en.isoformat(),
        "fecha_entrega_prevista": _iso(n.fecha_entrega_prevista),
        "estado_desde": _iso(estado_desde),
        "proveedor_adjudicado": (
            _proveedor(n.oferta_adjudicada.proveedor) if n.oferta_adjudicada else None
        ),
    }


def _a_dict(n) -> dict:
    # Las ofertas de sus partes, una vez para el resumen y la tabla del reparto.
    ofertas_partes = reparto.ofertas_de_las_partes(object_session(n), n.partes)
    eml = n.ultimo_adjunto("solicitud")
    correo_adjudicacion = n.ultimo_adjunto("adjudicacion")
    pedido = n.ultimo_adjunto("pedido_sap")
    correo_pedido = n.ultimo_adjunto("envio_pedido")
    return {
        **_resumen(n, n.historial[-1].cambiado_en if n.historial else None, ofertas_partes),
        "descripcion": n.descripcion,
        "motivo_cancelacion": n.motivo_cancelacion,
        "motivo_pocos_proveedores": n.motivo_pocos_proveedores,
        # Solo los adjuntos de la necesidad; el .eml generado va aparte.
        "adjuntos": [_adjunto(a) for a in n.adjuntos if a.tipo == "necesidad"],
        "historial": [
            {
                "estado_anterior": c.estado_anterior,
                "estado_nuevo": c.estado_nuevo,
                "peticionario": _peticionario(c.peticionario),
                "cambiado_en": c.cambiado_en.isoformat(),
            }
            for c in n.historial
        ],
        "cambios_peticionario": [
            {
                "peticionario_anterior": _peticionario(c.peticionario_anterior),
                "peticionario_nuevo": _peticionario(c.peticionario_nuevo),
                "cambiado_en": c.cambiado_en.isoformat(),
            }
            for c in n.cambios_peticionario
        ],
        "proveedores_solicitados": [
            _proveedor(s.proveedor)
            for s in sorted(n.solicitados, key=lambda s: clave_orden(s.proveedor.nombre))
        ],
        "solicitud_eml": _adjunto(eml) if eml else None,
        "solicitudes_eml": [_adjunto(a) for a in n.adjuntos if a.tipo == "solicitud"],
        "cambios_datos": [
            {
                "que": c.que,
                "detalle": c.detalle,
                "peticionario": _peticionario(c.peticionario),
                "cambiado_en": c.cambiado_en.isoformat(),
            }
            for c in n.cambios_datos
        ],
        "oferta_adjudicada_id": n.oferta_adjudicada_id,
        "fecha_entrega_inicial": _iso(n.fecha_entrega_inicial),
        "plazo_entrega_relativo": adjudicacion.plazo_relativo(n),
        "fecha_entrega_propuesta": _iso(adjudicacion.fecha_propuesta(n)),
        "adjudicacion_eml": _adjunto(correo_adjudicacion) if correo_adjudicacion else None,
        "numero_pedido_sap": n.numero_pedido_sap,
        "pedido_sap": _adjunto(pedido) if pedido else None,
        "pedido_sap_eml": _adjunto(correo_pedido) if correo_pedido else None,
        "retrasos": [
            {
                "fecha_anterior": r.fecha_anterior.isoformat(),
                "fecha_nueva": r.fecha_nueva.isoformat(),
                "motivo": r.motivo,
                "peticionario": _peticionario(r.peticionario),
                "registrado_en": r.registrado_en.isoformat(),
                "sin_efecto": historico.sin_efecto(n),
            }
            for r in n.retrasos
        ],
        "fecha_entrega_real": _iso(n.fecha_entrega_real),
        "comentario_entrega": n.comentario_entrega,
        "recordatorio_enviado_en": _iso(n.recordatorio_enviado_en),
        "aviso_pedido_sap_en": _iso(n.aviso_pedido_sap_en),
        "origen": _enlazada(n.origen) if n.origen else None,
        "partes": [_enlazada(p, ofertas_partes) for p in n.partes],
    }


def _enlazada(n, ofertas_partes: dict | None = None) -> dict:
    """La original de una parte o, con `ofertas_partes` ({id de la parte: su oferta}), una parte
    de una repartida, con lo necesario para contar cómo se repartió."""
    datos = {
        "id": n.id,
        "codigo": n.codigo,
        "estado": n.estado,
        "estado_texto": reparto.texto_estado(n),
    }
    if ofertas_partes is not None:
        # Una parte: lo necesario para contar en la original cómo se repartió.
        oferta = n.oferta_adjudicada or ofertas_partes.get(n.id)
        proveedor = oferta.proveedor if oferta else None
        datos |= {
            "proveedor": proveedor.nombre if proveedor else None,
            "proveedor_id": proveedor.id if proveedor else None,
            "lineas": [
                {"descripcion": li.descripcion, "cantidad": texto_decimal(li.cantidad)}
                for li in (oferta.lineas if oferta else [])
            ],
            "importe_sin_iva": texto_decimal(oferta.importe_sin_iva, 2) if oferta else None,
            "moneda": oferta.moneda if oferta else None,
            "numero_pedido_sap": n.numero_pedido_sap,
            "fecha_entrega_prevista": _iso(n.fecha_entrega_prevista),
            "fecha_entrega_real": _iso(n.fecha_entrega_real),
        }
    return datos


def _leer_subidos(lista):
    """Lee los archivos subidos. Devuelve (archivos, None) o (None, respuesta 413)."""
    subidos = []
    for f in lista:
        if not f.filename:
            continue
        # El tamaño se mira antes de leer el archivo para no cargar en memoria uno enorme.
        f.stream.seek(0, 2)
        tamano = f.stream.tell()
        f.stream.seek(0)
        try:
            archivos.comprobar_tamano(f.filename, tamano)
        except ArchivoDemasiadoGrande as e:
            return None, _demasiado_grande(e)
        subidos.append(
            ArchivoSubido(
                nombre=archivos.nombre_limpio(f.filename), tipo_mime=f.mimetype, datos=f.read()
            )
        )
    return subidos, None


def _demasiado_grande(e: ArchivoDemasiadoGrande):
    return respuesta_error(413, "archivo_demasiado_grande", str(e), {"archivo": e.nombre})


def _no_existe():
    return respuesta_error(404, "no_encontrado", "La necesidad no existe.")


# Lo que el navegador muestra sin ejecutar nada. Ni HTML ni SVG: abiertos desde
# ReMate podrían ejecutar código en su dirección. Se sirve con el tipo guardado y `nosniff`, así
# que un HTML que diga ser un PDF no se ejecuta.
SE_ABREN = {"application/pdf", "image/png", "image/jpeg", "image/gif", "image/webp"}
# Con un tipo genérico («application/octet-stream», el de los adjuntos de un .msg que no lo dice),
# el de la extensión, si es uno de los que se abren. Se sirve con ese tipo y `nosniff`.
POR_EXTENSION = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


def _tipo_para_abrir(adjunto) -> str | None:
    tipo = adjunto.tipo_mime.split(";")[0].strip().lower()
    if tipo in SE_ABREN:
        return tipo
    if tipo in ("", "application/octet-stream"):
        return POR_EXTENSION.get(PurePath(adjunto.nombre_archivo).suffix.lower())
    return None


def _archivo_en_disco(adjunto):
    """(ruta, None) si el archivo se puede servir; si no, (None, la respuesta de error)."""
    if adjunto.caducado_en is not None:
        return None, respuesta_error(
            410,
            "archivo_caducado",
            "El archivo se eliminó por antigüedad (ADR 0014): búscalo en Outlook o en SAP.",
        )
    ruta = archivos.ruta_absoluta(_raiz_archivos(), adjunto.ruta)
    if not ruta.is_file():
        current_app.logger.error("Falta en disco el adjunto %s (%s)", adjunto.id, adjunto.ruta)
        return None, respuesta_error(404, "no_encontrado", "El archivo no está en el servidor.")
    return ruta, None


def _enviar_archivo(adjunto, abrir: bool = False):
    ruta, error = _archivo_en_disco(adjunto)
    if error:
        return error
    en_linea = _tipo_para_abrir(adjunto) if abrir else None
    return send_file(
        ruta,
        mimetype=en_linea or adjunto.tipo_mime,
        as_attachment=en_linea is None,
        download_name=adjunto.nombre_archivo,
    )


ERRORES = {400: RespuestaError, 404: RespuestaError, 413: RespuestaError}
ERRORES_ESTADO = {**ERRORES, 409: RespuestaError}


@bp.get("/necesidades", responses={200: ResumenNecesidad})
def listar_necesidades():
    """Panel: todas las necesidades, de la más reciente a la más antigua. Las partes de una
    repartida con todas sus partes cerradas no salen: se ven dentro de la original (ADR 0017)."""
    with _sesion() as sesion:
        filas = necesidades.listar(sesion)
        ofertas_partes = reparto.ofertas_de_las_partes(
            sesion, [parte for n, _ in filas for parte in n.partes]
        )
        return [
            _resumen(n, fecha, ofertas_partes)
            for n, fecha in filas
            if n.origen is None or reparto.cierre(n.origen) is None
        ]


@bp.post("/necesidades", responses={201: SalidaNecesidad, 409: RespuestaError, **ERRORES})
def crear_necesidad(form: FormularioNecesidad):
    """Crea una necesidad en «Necesidad creada» y le asigna el código AAAAMMDDNN."""
    adjuntos, error = _leer_subidos(form.adjuntos)
    if error:
        return error
    with _sesion() as sesion:
        try:
            necesidad = necesidades.crear(
                sesion,
                _raiz_archivos(),
                titulo=request.form.get("titulo"),
                proyecto=request.form.get("proyecto"),
                descripcion=request.form.get("descripcion"),
                peticionario_id=form.peticionario_id,
                adjuntos=adjuntos,
            )
        except ArchivoDemasiadoGrande as e:
            return _demasiado_grande(e)
        except DemasiadasNecesidades as e:
            return respuesta_error(409, "codigo_agotado", str(e))
        current_app.logger.info("Necesidad creada: %s", necesidad.codigo)
        return _a_dict(necesidad), 201


@bp.get("/necesidades/<int:id>", responses={200: SalidaNecesidad, 404: RespuestaError})
def obtener_necesidad(path: RutaNecesidad):
    """Detalle de una necesidad con sus adjuntos, el historial y la solicitud de ofertas."""
    with _sesion() as sesion:
        necesidad = necesidades.obtener(sesion, path.id)
        if necesidad is None:
            return _no_existe()
        return _a_dict(necesidad)


@bp.put("/necesidades/<int:id>", responses={200: SalidaNecesidad, **ERRORES_ESTADO})
def actualizar_necesidad(path: RutaNecesidad, body: EntradaDatos):
    """Corrige título, proyecto, peticionario y descripción (solo en «Necesidad creada»)."""
    with _sesion() as sesion:
        necesidad = necesidades.actualizar(
            sesion,
            path.id,
            titulo=body.titulo,
            proyecto=body.proyecto,
            descripcion=body.descripcion,
            peticionario_id=body.peticionario_id,
        )
        if necesidad is None:
            return _no_existe()
        return _a_dict(necesidad)


@bp.post("/necesidades/<int:id>/cancelar", responses={200: SalidaNecesidad, **ERRORES_ESTADO})
def cancelar_necesidad(path: RutaNecesidad, body: EntradaCancelacion):
    """Cancela la necesidad con un motivo (no se puede si está «Entregado» o ya cancelada)."""
    with _sesion() as sesion:
        necesidad = necesidades.cancelar(
            sesion, path.id, peticionario_id=body.peticionario_id, motivo=body.motivo
        )
        if necesidad is None:
            return _no_existe()
        current_app.logger.info("Necesidad cancelada: %s", necesidad.codigo)
        return _a_dict(necesidad)


@bp.post("/necesidades/<int:id>/pedido-en-sap", responses={200: SalidaNecesidad, **ERRORES_ESTADO})
def confirmar_pedido_en_sap(path: RutaNecesidad, body: EntradaPedidoEnSap):
    """CU-006 — Confirma que el pedido está en SAP y fija la fecha de entrega prevista.
    Avisa en el momento a los avisados del pedido SAP; si no se puede, lo dice en `avisos` y
    la tarea diaria lo reintenta."""
    with _sesion() as sesion:
        necesidad = necesidades.confirmar_pedido_en_sap(
            sesion,
            path.id,
            peticionario_id=body.peticionario_id,
            fecha_entrega_prevista=body.fecha_entrega_prevista,
        )
        if necesidad is None:
            return _no_existe()
        aviso = avisos_pedido_sap.avisar_al_entrar(
            sesion, current_app.config["REMATE"], necesidad.id, fechas.hoy()
        )
        necesidad = sesion.get(type(necesidad), necesidad.id)
        return {**_a_dict(necesidad), "avisos": [aviso] if aviso else []}


@bp.post("/necesidades/<int:id>/adjuntos", responses={201: SalidaAdjunto, **ERRORES_ESTADO})
def anadir_adjuntos(path: RutaNecesidad, form: FormularioAdjuntos):
    """Añade adjuntos a la necesidad: en «Necesidad creada» o después de pedir
    ofertas y hasta adjudicar, con `peticionario_id` (va al historial)."""
    subidos, error = _leer_subidos(form.adjuntos)
    if error:
        return error
    with _sesion() as sesion:
        try:
            nuevos = necesidades.anadir_adjuntos(
                sesion, _raiz_archivos(), path.id, subidos, form.peticionario_id
            )
        except ArchivoDemasiadoGrande as e:
            return _demasiado_grande(e)
        if nuevos is None:
            return _no_existe()
        return [_adjunto(a) for a in nuevos], 201


@bp.get("/necesidades/<int:id>/adjuntos/<int:adjunto_id>", responses=ERRORES_DESCARGA)
def descargar_adjunto(path: RutaAdjunto, query: ConsultaAdjunto):
    """Descarga un adjunto con su nombre original. Con `abrir=true`, un PDF o una imagen se
    abre en el navegador (los adjuntos de las ofertas)."""
    with _sesion() as sesion:
        adjunto = necesidades.obtener_adjunto(sesion, path.id, path.adjunto_id)
        if adjunto is None:
            return respuesta_error(404, "no_encontrado", "El adjunto no existe.")
        return _enviar_archivo(adjunto, abrir=query.abrir)


@bp.get(
    "/necesidades/<int:id>/adjuntos/<int:adjunto_id>/vista",
    responses={200: None, **ERRORES_DESCARGA},
)
def ver_adjunto(path: RutaAdjunto):
    """Vista previa de un archivo de una oferta sin descargarlo: `{tipo, …}` con
    `tipo` `pdf`, `imagen`, `correo` (`de`, `fecha`, `asunto`, `cuerpo`, `adjuntos`), `texto`
    (`texto`), `tabla` (`hojas`: `{nombre, filas, mas_filas}`) o `no_disponible` (`motivo`).
    `410` si se borró por antigüedad."""
    with _sesion() as sesion:
        adjunto = necesidades.obtener_adjunto(sesion, path.id, path.adjunto_id)
        if adjunto is None:
            return respuesta_error(404, "no_encontrado", "El adjunto no existe.")
        ruta, error = _archivo_en_disco(adjunto)
        if error:
            return error
        return vista_previa.vista(adjunto, ruta)


@bp.post(
    "/necesidades/<int:id>/solicitud/borrador",
    responses={200: SalidaBorrador, **ERRORES_ESTADO},
)
def borrador_solicitud(path: RutaNecesidad, body: EntradaBorrador, query: ConsultaIdioma):
    """CU-002 — La IA redacta qué se pide; la aplicación pone el resto del correo. Con
    `idioma=en`, en inglés (pestaña «Inglés»)."""
    with _sesion() as sesion:
        datos = solicitudes.borrador(
            sesion, current_app.config["REMATE"], path.id, body.adjunto_ids, query.idioma
        )
        if datos is None:
            return _no_existe()
        return datos


@bp.post("/necesidades/<int:id>/solicitud", responses={200: SalidaNecesidad, **ERRORES_ESTADO})
def generar_solicitud(path: RutaNecesidad, body: EntradaSolicitud):
    """CU-002 — Genera el .eml (proveedores en CCO) y pasa a «En cotización»."""
    with _sesion() as sesion:
        try:
            necesidad = solicitudes.generar(
                sesion,
                _raiz_archivos(),
                path.id,
                peticionario_id=body.peticionario_id,
                proveedor_ids=body.proveedor_ids,
                adjunto_ids=body.adjunto_ids,
                cuerpo=body.cuerpo,
                motivo_pocos_proveedores=body.motivo_pocos_proveedores,
            )
        except ArchivoDemasiadoGrande:
            return respuesta_error(
                413,
                "archivo_demasiado_grande",
                "Con los adjuntos elegidos, el correo supera los 25 MB: quita alguno.",
            )
        if necesidad is None:
            return _no_existe()
        current_app.logger.info("Solicitud de ofertas generada: %s", necesidad.codigo)
        return _a_dict(necesidad)


@bp.patch("/necesidades/<int:id>/descripcion", responses={200: SalidaNecesidad, **ERRORES_ESTADO})
def cambiar_descripcion(path: RutaNecesidad, body: EntradaDescripcion):
    """Cambia la descripción después de pedir ofertas y hasta adjudicar (va al historial).
    `409` fuera de «En cotización» y «En evaluación» o en una parte de un reparto."""
    with _sesion() as sesion:
        necesidad = necesidades.cambiar_descripcion(
            sesion, path.id, descripcion=body.descripcion, peticionario_id=body.peticionario_id
        )
        if necesidad is None:
            return _no_existe()
        current_app.logger.info("Descripción cambiada: %s", necesidad.codigo)
        return _a_dict(necesidad)


@bp.post(
    "/necesidades/<int:id>/solicitud/ampliacion/borrador",
    responses={200: SalidaBorrador, **ERRORES_ESTADO},
)
def borrador_ampliacion(path: RutaNecesidad, body: EntradaBorrador, query: ConsultaIdioma):
    """El correo para pedir oferta a más proveedores: el mismo que el de la solicitud."""
    with _sesion() as sesion:
        datos = solicitudes.borrador(
            sesion,
            current_app.config["REMATE"],
            path.id,
            body.adjunto_ids,
            query.idioma,
            ampliacion=True,
        )
        if datos is None:
            return _no_existe()
        return datos


@bp.post(
    "/necesidades/<int:id>/solicitud/ampliacion",
    responses={200: SalidaNecesidad, **ERRORES_ESTADO},
)
def ampliar_solicitud(path: RutaNecesidad, body: EntradaAmpliacion):
    """Pide oferta a más proveedores hasta adjudicar: un .eml nuevo solo con ellos en CCO
    (se descarga de `solicitudes_eml`). `400` si a alguno ya se le pidió."""
    with _sesion() as sesion:
        try:
            necesidad = solicitudes.ampliar(
                sesion,
                _raiz_archivos(),
                path.id,
                peticionario_id=body.peticionario_id,
                proveedor_ids=body.proveedor_ids,
                adjunto_ids=body.adjunto_ids,
                cuerpo=body.cuerpo,
            )
        except ArchivoDemasiadoGrande:
            return respuesta_error(
                413,
                "archivo_demasiado_grande",
                "Con los adjuntos elegidos, el correo supera los 25 MB: quita alguno.",
            )
        if necesidad is None:
            return _no_existe()
        current_app.logger.info("Solicitud de ofertas ampliada: %s", necesidad.codigo)
        return _a_dict(necesidad)


@bp.get("/necesidades/<int:id>/solicitud.eml", responses=ERRORES_DESCARGA)
def descargar_solicitud(path: RutaNecesidad):
    """Descarga (o vuelve a descargar) el .eml de la solicitud de ofertas."""
    with _sesion() as sesion:
        necesidad = necesidades.obtener(sesion, path.id)
        eml = necesidad.ultimo_adjunto("solicitud") if necesidad else None
        if eml is None:
            return respuesta_error(404, "no_encontrado", "No hay solicitud generada.")
        return _enviar_archivo(eml)
