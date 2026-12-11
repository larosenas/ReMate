"""Etiquetas de proveedores (datos inventados).

Las pone ingeniería en «Listas» (mecanizado, utillajes, soldadura…) para filtrar al pedir ofertas.
Una etiqueta no se repite por mayúsculas, tildes ni espacios; se renombra o se borra para todos.
"""

import pytest

from app.servicios.etiquetas import COLORES

pytestmark = pytest.mark.usefixtures("listas_vacias")


def alta(cliente, nombre, etiquetas=None, email=None):
    cuerpo = {"nombre": nombre, "email": email or f"{nombre.lower()}@ej.example"}
    if etiquetas is not None:
        cuerpo["etiquetas"] = etiquetas
    respuesta = cliente.post("/api/proveedores", json=cuerpo)
    assert respuesta.status_code == 201, respuesta.json
    return respuesta.json


def nombres(etiquetas_de_proveedor):
    return [e["nombre"] for e in etiquetas_de_proveedor]


def etiquetas(cliente):
    return {e["nombre"]: e["proveedores"] for e in cliente.get("/api/etiquetas").json}


def test_alta_con_etiquetas_sin_repetir_y_ordenadas(cliente):
    proveedor = alta(cliente, "Alfa", [" soldadura ", "Mecanizado", "MECANIZADO", "", "Utillajes"])
    assert nombres(proveedor["etiquetas"]) == ["Mecanizado", "soldadura", "Utillajes"]
    [listado] = cliente.get("/api/proveedores").json
    assert listado["etiquetas"] == proveedor["etiquetas"]
    # Cada una con un color de la paleta, al azar.
    assert all(e["color"] in COLORES for e in listado["etiquetas"])


def test_una_etiqueta_que_ya_existe_se_reutiliza_con_su_nombre(cliente):
    alta(cliente, "Alfa", ["Estampación"])
    beta = alta(cliente, "Beta", ["  ESTAMPACION  "])
    # Sin distinguir mayúsculas ni tildes: es la misma, con el nombre que ya tenía.
    assert nombres(beta["etiquetas"]) == ["Estampación"]
    assert etiquetas(cliente) == {"Estampación": 2}


def test_cambiar_las_etiquetas_de_un_proveedor(cliente):
    alfa = alta(cliente, "Alfa", ["Mecanizado", "Soldadura"])
    ruta = f"/api/proveedores/{alfa['id']}"
    cambiado = cliente.patch(ruta, json={"etiquetas": ["Soldadura", "Pintura"]}).json
    assert nombres(cambiado["etiquetas"]) == ["Pintura", "Soldadura"]
    # Sin `etiquetas`, no cambian; con una lista vacía, se quitan todas.
    sin_cambio = cliente.patch(ruta, json={"nombre": "Alfa S.L."}).json
    assert sin_cambio["etiquetas"] == cambiado["etiquetas"]
    assert cliente.patch(ruta, json={"etiquetas": []}).json["etiquetas"] == []
    # La etiqueta se queda para sugerirla, aunque ya no la lleve nadie.
    assert etiquetas(cliente) == {"Mecanizado": 0, "Pintura": 0, "Soldadura": 0}


@pytest.mark.parametrize(
    ("valor", "mensaje"),
    [
        (["x" * 51], "como mucho 50 caracteres"),
        ([f"E{n}" for n in range(21)], "como mucho 20 etiquetas"),
    ],
)
def test_etiquetas_que_no_valen(cliente, valor, mensaje):
    respuesta = cliente.post(
        "/api/proveedores", json={"nombre": "Alfa", "email": "a@ej.example", "etiquetas": valor}
    )
    assert respuesta.status_code == 400
    assert respuesta.json["detalles"]["campo"] == "etiquetas"
    assert mensaje in respuesta.json["mensaje"]
    assert cliente.get("/api/proveedores").json == []


def test_listado_de_etiquetas_cuenta_los_proveedores_sin_los_eliminados(cliente):
    alta(cliente, "Alfa", ["Mecanizado"])
    beta = alta(cliente, "Beta", ["mecanizado", "Soldadura"])
    ruta = f"/api/proveedores/{beta['id']}"
    cliente.patch(ruta, json={"activo": False})
    # Desactivado sigue contando (se puede reactivar); eliminado, no.
    assert etiquetas(cliente) == {"Mecanizado": 2, "Soldadura": 1}
    assert cliente.post(f"{ruta}/baja", json={"motivo": "Registro duplicado"}).status_code == 204
    assert etiquetas(cliente) == {"Mecanizado": 1, "Soldadura": 0}


def test_renombrar_una_etiqueta_la_cambia_en_todos(cliente):
    alta(cliente, "Alfa", ["Mecanisado"])
    alta(cliente, "Beta", ["Mecanisado", "Soldadura"])
    [mala] = [e for e in cliente.get("/api/etiquetas").json if e["nombre"] == "Mecanisado"]
    respuesta = cliente.patch(f"/api/etiquetas/{mala['id']}", json={"nombre": " Mecanizado "})
    assert respuesta.status_code == 200
    assert respuesta.json == {
        "id": mala["id"],
        "nombre": "Mecanizado",
        "color": mala["color"],
        "proveedores": 2,
    }
    assert [nombres(p["etiquetas"]) for p in cliente.get("/api/proveedores").json] == [
        ["Mecanizado"],
        ["Mecanizado", "Soldadura"],
    ]
    # Solo cambiar mayúsculas también vale.
    assert (
        cliente.patch(f"/api/etiquetas/{mala['id']}", json={"nombre": "MECANIZADO"}).json["nombre"]
        == "MECANIZADO"
    )


def test_no_se_renombra_con_el_nombre_de_otra(cliente):
    alta(cliente, "Alfa", ["Mecanizado", "Soldadura"])
    soldadura = next(e for e in cliente.get("/api/etiquetas").json if e["nombre"] == "Soldadura")
    respuesta = cliente.patch(f"/api/etiquetas/{soldadura['id']}", json={"nombre": "mecanizado"})
    assert respuesta.status_code == 400
    assert respuesta.json["detalles"]["campo"] == "nombre"
    assert respuesta.json["mensaje"] == "Ya existe la etiqueta «Mecanizado»."
    vacia = cliente.patch(f"/api/etiquetas/{soldadura['id']}", json={"nombre": "  "})
    assert vacia.status_code == 400


def test_borrar_una_etiqueta_la_quita_de_todos(cliente):
    alta(cliente, "Alfa", ["Mecanizado", "Soldadura"])
    soldadura = next(e for e in cliente.get("/api/etiquetas").json if e["nombre"] == "Soldadura")
    assert cliente.delete(f"/api/etiquetas/{soldadura['id']}").status_code == 204
    [alfa] = cliente.get("/api/proveedores").json
    assert nombres(alfa["etiquetas"]) == ["Mecanizado"]
    assert etiquetas(cliente) == {"Mecanizado": 1}
    assert cliente.delete(f"/api/etiquetas/{soldadura['id']}").status_code == 404
    assert cliente.patch(f"/api/etiquetas/{soldadura['id']}", json={"nombre": "X"}).status_code == (
        404
    )


def test_cambiar_el_color_de_una_etiqueta(cliente):
    alta(cliente, "Alfa", ["Mecanizado"])
    [etiqueta] = cliente.get("/api/etiquetas").json
    ruta = f"/api/etiquetas/{etiqueta['id']}"
    respuesta = cliente.patch(ruta, json={"color": "violeta"})
    assert respuesta.status_code == 200
    assert (respuesta.json["nombre"], respuesta.json["color"]) == ("Mecanizado", "violeta")
    [proveedor] = cliente.get("/api/proveedores").json
    assert proveedor["etiquetas"][0]["color"] == "violeta"
    # Renombrar no cambia el color.
    assert cliente.patch(ruta, json={"nombre": "Mecanizados"}).json["color"] == "violeta"
    malo = cliente.patch(ruta, json={"color": "#ff0000"})
    assert malo.status_code == 400
    assert malo.json["detalles"]["campo"] == "color"


@pytest.mark.usefixtures("limpiar")
def test_los_avisados_del_pedido_sap_no_llevan_etiquetas(cliente):
    respuesta = cliente.post(
        "/api/avisados-pedido-sap",
        json={"nombre": "Ana", "email": "ana@ej.example", "etiquetas": ["Mecanizado"]},
    )
    assert respuesta.status_code == 201
    assert "etiquetas" not in respuesta.json
    assert cliente.get("/api/etiquetas").json == []


# --- Casos límite ------------------------------------------------------------------------------


@pytest.mark.parametrize("nombre", ["ﬃ" * 34, "각" * 34])
def test_un_nombre_cuya_clave_se_alarga_da_400(cliente, nombre):
    """«ﬃ» pasa a «ffi» al normalizar: la clave pasaba de 100 y daba 500."""
    respuesta = cliente.post(
        "/api/proveedores", json={"nombre": "Alfa", "email": "a@ej.example", "etiquetas": [nombre]}
    )
    assert respuesta.status_code == 400
    assert respuesta.json["detalles"]["campo"] == "etiquetas"


@pytest.mark.parametrize("nombre", ["́", "​", "̈́"])
def test_una_etiqueta_sin_letras_ni_numeros_no_vale(cliente, nombre):
    """Solo un acento o un espacio de ancho cero creaba etiquetas que no se ven."""
    respuesta = cliente.post(
        "/api/proveedores", json={"nombre": "Alfa", "email": "a@ej.example", "etiquetas": [nombre]}
    )
    assert respuesta.status_code == 400
    assert "alguna letra o número" in respuesta.json["mensaje"]


@pytest.mark.parametrize("nombre", ["Sol\x00dadura", "Sol\ud800dadura"])
def test_caracteres_que_no_se_pueden_guardar_dan_400(cliente, nombre):
    """Un NUL o un sustituto suelto daban 500 (también en el nombre del proveedor)."""
    etiqueta = cliente.post(
        "/api/proveedores", json={"nombre": "Alfa", "email": "a@ej.example", "etiquetas": [nombre]}
    )
    # Un sustituto suelto ya lo para la validación de la API (otra forma de error); un NUL, el
    # servicio, en su campo.
    assert etiqueta.status_code == 400
    assert etiqueta.json["detalles"].get("campo", "etiquetas") == "etiquetas"
    proveedor = cliente.post("/api/proveedores", json={"nombre": nombre, "email": "b@ej.example"})
    assert proveedor.status_code == 400
    assert proveedor.json["detalles"].get("campo", "nombre") == "nombre"
    alta(cliente, "Gamma", ["Pintura"])
    [pintura] = cliente.get("/api/etiquetas").json
    renombrada = cliente.patch(f"/api/etiquetas/{pintura['id']}", json={"nombre": nombre})
    assert renombrada.status_code == 400


def test_una_etiqueta_asignada_no_se_borra_a_la_vez(app, cliente, monkeypatch):
    """Antes, si otra persona borraba la etiqueta mientras se asignaba, daba 500. Ahora la
    etiqueta encontrada queda bloqueada hasta guardar: el borrado espera."""
    from sqlalchemy import text
    from sqlalchemy.exc import OperationalError

    from app.modelos.listas import Etiqueta
    from app.servicios import etiquetas as servicio

    alta(cliente, "Alfa", ["Soldadura"])
    [soldadura] = cliente.get("/api/etiquetas").json
    original, borrado = servicio.resolver, []

    def resolver(sesion, nombres):
        resueltas = original(sesion, nombres)
        with app.extensions["remate.sesiones"]() as otra:
            otra.execute(text("SET LOCAL lock_timeout = '300ms'"))
            try:
                otra.delete(otra.get(Etiqueta, soldadura["id"]))
                otra.commit()
                borrado.append(True)
            except OperationalError:
                otra.rollback()
        return resueltas

    monkeypatch.setattr(servicio, "resolver", resolver)
    beta = alta(cliente, "Beta", ["Soldadura"])
    assert borrado == []
    assert nombres(beta["etiquetas"]) == ["Soldadura"]


@pytest.mark.parametrize("operacion", ["alta", "edicion"])
def test_si_la_etiqueta_desaparece_al_guardar_se_dice(app, cliente, monkeypatch, operacion):
    """Si aun así la etiqueta ya no está al guardar, un 400 claro en vez de un 500 (en el alta se
    confundía con un correo repetido)."""
    from sqlalchemy import text

    from app.servicios import etiquetas as servicio

    gamma = alta(cliente, "Gamma", ["Soldadura"])
    original = servicio.resolver

    def resolver(sesion, nombres):
        resueltas = original(sesion, nombres)
        # Como si se hubiera borrado entre medias.
        sesion.execute(text("DELETE FROM etiquetas WHERE id = :id"), {"id": resueltas[0].id})
        return resueltas

    monkeypatch.setattr(servicio, "resolver", resolver)
    if operacion == "alta":
        respuesta = cliente.post(
            "/api/proveedores",
            json={"nombre": "Beta", "email": "b@ej.example", "etiquetas": ["Soldadura"]},
        )
    else:
        respuesta = cliente.patch(
            f"/api/proveedores/{gamma['id']}", json={"etiquetas": ["Soldadura"]}
        )
    assert respuesta.status_code == 400
    assert respuesta.json["detalles"]["campo"] == "etiquetas"
    assert "vuelve a guardar" in respuesta.json["mensaje"]


def test_cargar_un_proveedor_no_consulta_sus_etiquetas(app, cliente):
    """Antes, con la carga «selectin», cada proveedor cargado (por ejemplo, el de una oferta)
    consultaba sus etiquetas aunque no se usaran."""
    from sqlalchemy import event, select

    from app.modelos.listas import Proveedor

    alta(cliente, "Alfa", ["Soldadura"])
    consultas = []

    def contar(conexion, cursor, sentencia, parametros, contexto, muchos):
        consultas.append(sentencia)

    motor = app.extensions["remate.motor"]
    with app.extensions["remate.sesiones"]() as sesion:
        event.listen(motor, "before_cursor_execute", contar)
        try:
            sesion.scalars(select(Proveedor)).all()
        finally:
            event.remove(motor, "before_cursor_execute", contar)
    assert len(consultas) == 1


def test_una_etiqueta_nueva_lleva_un_color_que_no_tiene_otra(cliente):
    """Mientras quede alguno libre, cada etiqueta nueva tiene su color."""
    alta(cliente, "Alfa", [f"E{n}" for n in range(len(COLORES))])
    colores = [e["color"] for e in cliente.get("/api/etiquetas").json]
    assert sorted(colores) == sorted(COLORES)
    # Con todos ocupados, uno de los menos usados: ninguno se repite tres veces.
    alta(cliente, "Beta", [f"F{n}" for n in range(len(COLORES))])
    usados = [e["color"] for e in cliente.get("/api/etiquetas").json]
    assert all(usados.count(c) == 2 for c in COLORES)
