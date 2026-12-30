"""«Cambiar el pedido» con los mismos campos con que se pidió (H-054,
30/12/2026; OK de Ivan del 30/12).

En la ficha de una tarjeta, «Cambiar el pedido, las fases o quiénes
aprueban» abría otro formulario (el de antes, por tipo de pieza): otras
palabras, las medidas y «Desde/Hasta» vacías, tipos de pieza que nadie eligió
y el pedido mezclado con el detalle en «Qué se necesita (texto libre)». Ahora
abre lo que se pidió (lo tildado, sus datos, el detalle y el vencimiento) y
`PUT /calendario/tareas/{id}/entregas` cambia solo lo que viene:

- `pedido`: lo tildado y los datos del tipo de tarea, lo escrito y el
  vencimiento; el «detalle» del brief se arma de nuevo como al nacer (lo
  pedido con sus medidas y, abajo, lo escrito).
- Sin `brief`, lo que cargó el formulario de antes (medidas, fechas) queda.
- Sin `fases` o sin `aprobadores`, quedan como están.

Las pruebas con la API necesitan una base Postgres (TEST_DATABASE_URL); sin
ella se saltean. Las puras corren siempre.
"""
import os
from datetime import timedelta

import pytest
from pydantic import ValidationError

from app.api.routes.entregas import EntregaConfig, PedidoCambiado
from app.services.entregas import brief_con_el_pedido, detalle_sin_pedido
from app.services.tipos_de_tarea import descripcion_del_pedido, nombre_con_las_opciones_nuevas

URL = os.environ.get("TEST_DATABASE_URL")

PEDIDO = "Banners: Header (web 1920×416 · mobile 640×260)\nCTA: Ver ofertas"


# ---------------------------------------------------------------------------
# Puras
# ---------------------------------------------------------------------------

def test_el_detalle_sin_el_pedido_de_adelante():
    assert detalle_sin_pedido(f"{PEDIDO}\nUsar el KV de Navidad", PEDIDO) == "Usar el KV de Navidad"
    assert detalle_sin_pedido(PEDIDO, PEDIDO) == ""
    # Si no empieza con el pedido (lo cambió el formulario de antes), entero: no se adivina.
    assert detalle_sin_pedido("Otra cosa", PEDIDO) == "Otra cosa"
    assert detalle_sin_pedido("  Algo  ", None) == "Algo"
    assert detalle_sin_pedido(None, PEDIDO) == ""


def test_el_brief_se_arma_como_al_nacer_y_no_pierde_lo_de_antes():
    nuevo = "Banners: Header (web 1920×416 · mobile 640×260), Carrito (web 368×140)"
    brief = {"detalle": f"{PEDIDO}\nUsar el KV", "medidas": "1920x480", "desde": "2026-12-01"}
    # Cambió lo tildado: el pedido de adelante es el nuevo y lo escrito queda.
    assert brief_con_el_pedido(brief, PEDIDO, nuevo) == {
        "detalle": f"{nuevo}\nUsar el KV", "medidas": "1920x480", "desde": "2026-12-01",
    }
    # Cambió lo escrito: va eso, abajo del pedido.
    assert brief_con_el_pedido(brief, PEDIDO, PEDIDO, "Con el logo arriba")["detalle"] == f"{PEDIDO}\nCon el logo arriba"
    # Sin pedido ni nada escrito, no queda un detalle vacío.
    assert brief_con_el_pedido({"detalle": "x", "medidas": "A4"}, None, None, "") == {"medidas": "A4"}
    # No toca el brief que recibe.
    assert brief["detalle"] == f"{PEDIDO}\nUsar el KV"


def test_el_nombre_automatico_sigue_a_lo_tildado_y_el_escrito_se_respeta():
    assert nombre_con_las_opciones_nuevas(
        "Navidad - Banners: Header", "Navidad", "banners", ["Header"], ["Header", "Carrito"],
    ) == "Navidad - Banners: Header y Carrito"
    # Una tarjeta sin acción se llama solo con el tipo.
    assert nombre_con_las_opciones_nuevas("Banners: Header", "", "banners", ["Header"], ["Carrito"]) == "Banners: Carrito"
    assert nombre_con_las_opciones_nuevas("Banners de verano", "Navidad", "banners", ["Header"], ["Carrito"]) is None
    assert nombre_con_las_opciones_nuevas("Navidad - Banners: Header", "Navidad", "banners", ["Header"], ["Header"]) is None


def test_solo_viaja_lo_que_cambia():
    """«Cambiar el pedido» manda solo lo que se tocó: sin fases ni aprobadores
    también es un cuerpo válido, y una pantalla de antes (que manda todo) sigue
    andando."""
    c = EntregaConfig(tipoPieza="banner", pedido={"detalle": "Con el logo arriba"})
    assert c.fases is None and c.aprobadores is None and c.pideSku is None
    assert "brief" not in c.model_fields_set
    assert c.pedido.model_fields_set == {"detalle"}
    viejo = EntregaConfig(tipoPieza="banner", brief={"detalle": "x"}, aprobadores=[1], fases=[{"nombre": "Boceto"}])
    assert "brief" in viejo.model_fields_set and viejo.pedido is None
    # El vencimiento y el detalle se pueden sacar a propósito.
    p = PedidoCambiado(vence=None, detalle=None)
    assert p.model_fields_set == {"vence", "detalle"}
    with pytest.raises(ValidationError):
        PedidoCambiado(vence="1990-01-01")
    with pytest.raises(ValidationError):
        PedidoCambiado(detalle="x" * 5001)


# ---------------------------------------------------------------------------
# Con la API y una base de verdad
# ---------------------------------------------------------------------------

if URL:
    from sqlalchemy import select

    from app.models.calendario import CalendarioTarea
    from app.models.entregas import CalendarioEntrega, CalendarioFase
    from test_tablero_agencia_api import Cliente, _pedir_banners, correr

_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")


async def _guardado(d, tarea_id):
    async with d.Sesion() as s:
        t = await s.get(CalendarioTarea, tarea_id)
        e = await s.get(CalendarioEntrega, tarea_id)
        fases = (await s.execute(
            select(CalendarioFase).where(CalendarioFase.tarea_id == tarea_id).order_by(CalendarioFase.orden)
        )).scalars().all()
        return t, e, [f.nombre for f in fases]


@_con_base
def test_cambiar_lo_tildado_el_detalle_y_la_fecha_como_se_pidio():
    async def prueba(d):
        lider = Cliente(d.http, d.lider)
        tarea_id, _ = await _pedir_banners(d, d.lider, opciones=["Header"], descripcion="Usar el KV de Navidad")
        detalle = (await lider.get(f"/calendario/tareas/{tarea_id}/entregas")).json()
        # Lo que abre el formulario: lo tildado, sus datos y el detalle sin el pedido adelante.
        assert detalle["tarea"]["opciones"] == ["Header"] and detalle["tarea"]["detalles"] == {"cta": "Ver ofertas"}
        assert detalle_sin_pedido(detalle["brief"]["detalle"], detalle["tarea"]["pedido"]) == "Usar el KV de Navidad"

        vence = (d.hoy + timedelta(days=40)).isoformat()
        r = await lider.put(f"/calendario/tareas/{tarea_id}/entregas", json={
            "tipoPieza": "banner",
            "pedido": {"opciones": ["Header", "Carrito"], "detalles": {"cta": "Ver más"},
                       "detalle": "Usar el KV nuevo", "vence": vence},
        })
        assert r.status_code == 200, r.text
        t, e, fases = await _guardado(d, tarea_id)
        assert t.opciones == ["Header", "Carrito"] and t.detalles == {"cta": "Ver más"}
        assert t.descripcion == "Usar el KV nuevo"
        # La fecha elegida a mano manda: deja de moverse con la acción.
        assert t.vence.isoformat() == vence and t.ancla is None and t.ancla_dias is None
        # El nombre automático sigue a lo tildado.
        assert t.titulo == f"{d.ciber.nombre} - Banners: Header y Carrito"
        pedido = descripcion_del_pedido("banners", ["Header", "Carrito"], {"cta": "Ver más"})
        assert e.brief == {"detalle": f"{pedido}\nUsar el KV nuevo"}
        # Lo que no vino no cambió.
        assert e.aprobadores == [d.lider.id] and fases == ["Pedido"] and e.tipo_pieza == "banner"

        # Sacar la fecha y el detalle a propósito.
        r = await lider.put(f"/calendario/tareas/{tarea_id}/entregas", json={
            "tipoPieza": "banner", "pedido": {"vence": None, "detalle": None}})
        assert r.status_code == 200, r.text
        t, e, _ = await _guardado(d, tarea_id)
        assert t.vence is None and t.descripcion is None and e.brief == {"detalle": pedido}
    correr(prueba)


@_con_base
def test_lo_del_formulario_de_antes_no_se_pierde_y_solo_cambia_lo_que_viene():
    async def prueba(d):
        lider = Cliente(d.http, d.lider)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        # Una tarjeta cargada con el formulario de antes: medidas, fechas y fases propias.
        r = await lider.put(f"/calendario/tareas/{tarea_id}/entregas", json={
            "tipoPieza": "banner", "aprobadores": [d.lider.id], "fases": [{"nombre": "Boceto"}, {"nombre": "Arte final"}],
            "brief": {"medidas": "1920x480", "desde": "2026-12-01", "hasta": "2026-12-04", "detalle": "Header y cta"},
        })
        assert r.status_code == 200, r.text
        _, _, fases_antes = await _guardado(d, tarea_id)

        # Solo quiénes aprueban: el pedido y las fases quedan.
        r = await lider.put(f"/calendario/tareas/{tarea_id}/entregas", json={
            "tipoPieza": "banner", "aprobadores": [d.aprob2.id, d.lucia.id]})
        assert r.status_code == 200, r.text
        t, e, fases = await _guardado(d, tarea_id)
        assert e.aprobadores == [d.aprob2.id, d.lucia.id] and fases == fases_antes == ["Boceto", "Arte final"]
        assert e.brief == {"medidas": "1920x480", "desde": "2026-12-01", "hasta": "2026-12-04", "detalle": "Header y cta"}

        # Solo el detalle: lo de antes (medidas, fechas) sigue ahí.
        r = await lider.put(f"/calendario/tareas/{tarea_id}/entregas", json={
            "tipoPieza": "banner", "pedido": {"detalle": "Header y cta, con el logo arriba"}})
        assert r.status_code == 200, r.text
        t, e, _ = await _guardado(d, tarea_id)
        pedido = descripcion_del_pedido("banners", ["Header", "Checkout"], {"cta": "Ver ofertas"})
        assert e.brief["medidas"] == "1920x480" and e.brief["desde"] == "2026-12-01" and e.brief["hasta"] == "2026-12-04"
        assert e.brief["detalle"] == f"{pedido}\nHeader y cta, con el logo arriba"
        assert t.opciones == ["Header", "Checkout"] and t.titulo == f"{d.ciber.nombre} - Banners: Header y Checkout"
    correr(prueba)


@_con_base
def test_el_nombre_escrito_a_mano_se_respeta_y_lo_que_no_vale_no_cambia_nada():
    async def prueba(d):
        lider = Cliente(d.http, d.lider)
        tarea_id, _ = await _pedir_banners(d, d.lider, titulo="Banners de verano")
        r = await lider.put(f"/calendario/tareas/{tarea_id}/entregas", json={
            "tipoPieza": "banner", "pedido": {"opciones": ["Carrito"]}})
        assert r.status_code == 200, r.text
        t, e, _ = await _guardado(d, tarea_id)
        assert t.titulo == "Banners de verano" and t.opciones == ["Carrito"]
        # El CTA quedó: solo cambió lo tildado.
        assert t.detalles == {"cta": "Ver ofertas"} and "CTA: Ver ofertas" in e.brief["detalle"]

        # Un CTA que no existe: 422 con el porqué, y nada cambia.
        r = await lider.put(f"/calendario/tareas/{tarea_id}/entregas", json={
            "tipoPieza": "banner", "pedido": {"detalles": {"cta": "Comprá ya"}, "detalle": "No va"}})
        assert r.status_code == 422 and "Comprá ya" in r.json()["detail"]
        t2, e2, _ = await _guardado(d, tarea_id)
        assert t2.detalles == {"cta": "Ver ofertas"} and t2.descripcion == t.descripcion and e2.brief == e.brief

        # Una tarjeta sin tipo («Otra cosa»): no hay piezas para tildar.
        sin_tipo = f"ta-st-{d.sufijo}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": sin_tipo, "titulo": "Video de fin de año", "para": "agencia", "agencia": f"Agencia Pampa {d.sufijo}"})
        assert r.status_code == 201, r.text
        r = await lider.put(f"/calendario/tareas/{sin_tipo}/entregas", json={
            "tipoPieza": "otro", "pedido": {"opciones": ["Header"]}})
        assert r.status_code == 422 and "detalle" in r.json()["detail"]
        # Pero el detalle sí.
        r = await lider.put(f"/calendario/tareas/{sin_tipo}/entregas", json={
            "tipoPieza": "otro", "pedido": {"detalle": "30 segundos, horizontal"}})
        assert r.status_code == 200, r.text
        _, e, _ = await _guardado(d, sin_tipo)
        assert e.brief == {"detalle": "30 segundos, horizontal"}

        # A una tarea sin entregas no se le ponen sin fases ni aprobadores.
        comun = f"ta-co-{d.sufijo}"
        r = await lider.post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": comun, "titulo": "Revisar textos", "asignadoA": d.lucia.id})
        assert r.status_code == 201, r.text
        r = await lider.put(f"/calendario/tareas/{comun}/entregas", json={"tipoPieza": "otro"})
        assert r.status_code == 422 and "fases" in r.json()["detail"]
    correr(prueba)
