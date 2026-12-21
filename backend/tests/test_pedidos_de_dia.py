"""Los pedidos de cambios se construyen de día (Ivan, 15/12/2026: «si yo apruebo el plan el Escuadrón
pueda programarlo en el horario laboral… y que los cambios puedan empezar a verse en vivo»). La rutina de
los pedidos abre `☀️ Pedido #N` desde una rama `dia/…`: el archivo de la oficina lo tiene que reconocer."""
from app.services import agentes
from app.services import escuadron_archivo as archivo


def _pr(titulo: str, rama: str = "x", asociacion: str = "OWNER") -> dict:
    return {"title": titulo, "head": {"ref": rama}, "author_association": asociacion}


def test_el_pr_de_dia_es_del_escuadron():
    assert archivo.es_del_escuadron(_pr("☀️ Pedido #7: Filtrar Clientes VIP por mes"))
    assert archivo.es_del_escuadron(_pr("Filtro por mes", rama="dia/2026-12-16-pedido-7"))
    assert archivo.es_del_escuadron(_pr("🌙 Pedido #8: algo", rama="nocturno/2026-12-16-algo"))
    # Un desconocido no entra aunque use el sol.
    assert not archivo.es_del_escuadron(_pr("☀️ Pedido #9", asociacion="NONE"))


def test_el_pr_de_dia_es_de_clara_si_no_nombra_a_nadie():
    assert archivo.autores_de("☀️ Pedido #7: Filtrar Clientes VIP por mes") == ["clara"]
    assert archivo.autores_de("☀️ Pedido #7", "Lo programó Bruno y lo probó Ramiro") == ["bruno", "ramiro"]


def test_el_agente_cuenta_que_se_construye_en_el_dia():
    assert "de 8 a 18" in agentes.INSTRUCCION_PUEDE_PEDIR and "a la noche" in agentes.INSTRUCCION_PUEDE_PEDIR
    assert "horario de trabajo" in agentes.HERRAMIENTA_PEDIR_CAMBIO["description"]
