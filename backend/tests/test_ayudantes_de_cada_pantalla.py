"""Quién del Escuadrón atiende cada pantalla (Ivan, 15/12/2026: «te dije que revises todas las herramientas, el
asistente de cada uno debe ser el que tiene la tarea»). Ver app/services/ayudantes.py.

- La lista es la misma que PANTALLAS_CON_AYUDANTE del front, y cada pantalla pone de verdad a ese ayudante.
- La oficina y la guía dicen quién atiende cada pantalla hoy (decían que Valentina «atiende Precios y Finanzas» y
  nombraban solo algunos).
- Lo que gasta cada ayudante tiene su nombre en el informe de uso de IA (AiUsageTab.tsx).
Sin base ni red.
"""
import re
from pathlib import Path

from app.services import ayudantes, escuadron, guia

FRONT = Path(__file__).resolve().parents[2] / "frontend"


def _pantallas_con_ayudante_del_front() -> list[str]:
    ts = (FRONT / "lib" / "chat" / "conversacion.ts").read_text(encoding="utf-8")
    bloque = ts[ts.index("export const PANTALLAS_CON_AYUDANTE = ["):]
    bloque = bloque[:bloque.index("]")]
    return re.findall(r"'([^']+)'", bloque)


def test_son_las_mismas_pantallas_que_las_del_front():
    del_front = _pantallas_con_ayudante_del_front()
    assert len(del_front) == len(set(del_front)) == len(ayudantes.RUTAS) == len(set(ayudantes.RUTAS))
    assert set(ayudantes.RUTAS) == set(del_front)


def _lo_que_pone_la_pantalla(ruta: str) -> str:
    """Su page.tsx y, si su carpeta tiene layout.tsx (Clientes VIP, desde las herramientas del 22/12/2026: el ayudante
    va en el marco del layout, que no se vuelve a montar al pasar de una herramienta a otra), el layout y los
    componentes que importa."""
    carpeta = FRONT / "app" / "(dashboard)" / ruta.lstrip("/")
    textos = [(carpeta / "page.tsx").read_text(encoding="utf-8")]
    layout = carpeta / "layout.tsx"
    if layout.exists():
        texto = layout.read_text(encoding="utf-8")
        textos.append(texto)
        for importado in re.findall(r'from "@/(components/[^"]+)"', texto):
            archivo = FRONT / f"{importado}.tsx"
            if archivo.exists():
                textos.append(archivo.read_text(encoding="utf-8"))
    return "\n".join(textos)


def test_cada_pantalla_pone_a_su_ayudante():
    componente = {"lucia": "<LuciaEn", "valentina": "<ValentinaEn", "ramiro": "<RamiroEn"}
    for p in ayudantes.PANTALLAS:
        for ruta in p.rutas:
            assert componente[p.agente] in _lo_que_pone_la_pantalla(ruta), (ruta, p.agente)
    assert set(ayudantes.NOMBRES) == {p.agente for p in ayudantes.PANTALLAS}


def test_en_una_linea():
    assert ayudantes.de("ramiro") == "la Validación de Redes Sociales"
    assert ayudantes.de("valentina") == ("Buscar precios, Listas de monitoreo, Productos Tienda Inglesa, Mi competencia, "
                                          "Finanzas, Cuentas de Finanzas y Clientes VIP")
    linea = ayudantes.en_una_linea()
    assert linea.startswith("Lucía en Cenefas, el motor v2 de cenefas")
    assert "el Convertidor y el Diccionario; Valentina en Buscar precios" in linea
    assert linea.endswith("; y Ramiro en la Validación de Redes Sociales")


def test_en_buscar_precios_tambien_se_piden_cambios():
    """Hasta el 21/12/2026 el chat de Buscar precios (precios_ia) no tenía la herramienta y la oficina y la guía
    decían «no en Buscar precios». Ahora la tiene, como el resto: ya no hay pantallas sin pedidos."""
    from types import SimpleNamespace

    from app.services import agentes, precios_ia

    con_permiso = SimpleNamespace(id=7, permissions=["ai.precios", "escuadron.pedir"], is_superuser=False,
                                  clave_fija=False, es_externo=False)
    sin_permiso = SimpleNamespace(id=8, permissions=["ai.precios"], is_superuser=False, clave_fija=False,
                                  es_externo=False)
    assert agentes.HERRAMIENTA_PEDIR_CAMBIO in precios_ia.herramientas_de_consulta(con_permiso)
    assert agentes.HERRAMIENTA_PEDIR_CAMBIO not in precios_ia.herramientas_de_consulta(sin_permiso)
    assert not hasattr(ayudantes, "sin_pedidos_de_cambios")


def test_la_oficina_dice_quien_atiende_cada_pantalla_hoy():
    viejos = ("atiende Precios y Finanzas", "Valentina en Clientes VIP o en Finanzas, Lucía en Cenefas",
              "Lucía en Cenefas y el Convertidor (las descripciones y las columnas)")
    for clave, prompt in escuadron.SYSTEM_PROMPTS.items():
        assert f"Hoy: {ayudantes.en_una_linea()}." in prompt, clave
        # Solo las herramientas que tienen un agente abajo a la derecha (la revisión del 21/12/2026: «en todas
        # menos en Buscar precios» no era cierto; la mayoría no tiene, y ahí se pide en «Tus pedidos», a Clara).
        # Desde el 21/12/2026 también en Buscar precios.
        assert "de las herramientas que lo tienen (también en Buscar precios)" in prompt, clave
        assert "no en Buscar precios" not in prompt, clave
        assert "en todas menos en" not in prompt and "a Clara en «Tus pedidos»" in prompt, clave
        for viejo in viejos:
            assert viejo not in prompt, (clave, viejo)
    valentina = escuadron.POR_CLAVE["valentina"].que_hace
    for pantalla in ("Listas de monitoreo", "Productos Tienda Inglesa", "Mi competencia", "Cuentas de Finanzas",
                     "Clientes VIP"):
        assert pantalla in valentina, pantalla
    assert "el Diccionario" in escuadron.POR_CLAVE["lucia"].que_hace
    # Don Tino ya no está en las herramientas.
    assert "En las herramientas no está: ahí está quien tiene la tarea." in escuadron.SYSTEM_PROMPTS["sofia"]


def test_la_guia_de_la_oficina_tambien():
    texto = guia.como_texto(base_url="https://core.example")
    assert ayudantes.en_una_linea() in texto
    assert "(Valentina en Clientes VIP o en Finanzas, Lucía en Cenefas)" not in texto
    assert "(también en Buscar precios)" in texto and "en todas menos en" not in texto
    assert "no en Buscar precios" not in texto


def test_lo_que_gasta_cada_ayudante_tiene_su_nombre_en_el_informe_de_ia():
    from app.services import valentina_competencia, valentina_listas_y_tienda, valentina_vip
    from app.services.cenefas import chat_cenefas
    from app.services.facturacion import chat_finanzas
    from app.services.rrss import ramiro_chat

    claves = {chat_cenefas.FEATURE_DE_SIEMPRE, chat_finanzas.FEATURE_DE_SIEMPRE, valentina_competencia.FEATURE,
              ramiro_chat.FEATURE, valentina_vip.FEATURE,
              *(p.feature for p in chat_cenefas.PROPIAS.values()), *chat_finanzas.FEATURES.values(),
              *(p.feature for p in valentina_listas_y_tienda.PANTALLAS.values())}
    assert {"lucia_diccionario", "lucia_cenefas_v2", "valentina_cuentas"} <= claves
    tab = (FRONT / "app" / "(dashboard)" / "admin" / "AiUsageTab.tsx").read_text(encoding="utf-8")
    nombres = tab[tab.index("const FEATURE_LABELS"):]
    nombres = nombres[:nombres.index("};")]
    sin_nombre = sorted(c for c in claves if not re.search(rf"^\s*{c}:\s*\"", nombres, re.MULTILINE))
    assert sin_nombre == []
    # Cada pantalla nueva con su clave: ninguna comparte la de otra (si no, el tope de una frenaría a la otra).
    propias = [p.feature for c, p in chat_cenefas.PROPIAS.items() if not c.startswith("cenefas_v2")]
    assert len(propias) == len(set(propias)) and chat_cenefas.FEATURE_DE_SIEMPRE not in propias
    assert chat_finanzas.FEATURE_DE_SIEMPRE not in chat_finanzas.FEATURES.values()
