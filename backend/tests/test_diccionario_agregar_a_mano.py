"""El Diccionario deja agregar un SKU a mano (H-103, Sofía 26/11/2026).

Vacío decía «se completa al usar el Convertidor» y no había botón para agregar: quien quería dejar listo un producto
antes del Excel del mes no podía. Corregir era un lápiz de 14 px y había que tocar el ✓. Ahora hay «Agregar un SKU»
arriba de la lista (usa el mismo PATCH del catálogo, que es un upsert; si el SKU ya tiene otra descripción, pregunta
antes de reemplazarla), Enter guarda, Escape cancela, los botones son más grandes y el error del servidor se lee.
"""
import json
import pathlib

RAIZ = pathlib.Path(__file__).resolve().parents[2]
PANTALLA = RAIZ / "frontend" / "app" / "(dashboard)" / "materiales" / "diccionario" / "page.tsx"


def test_la_pantalla_tiene_el_alta_y_pregunta_antes_de_pisar():
    fuente = PANTALLA.read_text(encoding="utf-8")
    assert "async function agregarSku()" in fuente
    assert "convertidorApi.updateDescripcion(sku, descripcion)" in fuente
    assert 't("diccionario.yaExiste"' in fuente and "preguntar(" in fuente, "una descripción que ya existe no se pisa sin preguntar"
    assert 'e.key === "Enter"' in fuente and 'e.key === "Escape"' in fuente, "Enter guarda y Escape cancela"
    assert "detalleDelError(err)" in fuente, "el motivo del servidor se muestra"


def test_los_textos_estan_en_los_tres_idiomas_y_el_vacio_ya_no_manda_solo_al_convertidor():
    claves = ("agregarTitulo", "agregarSku", "agregarDescripcion", "agregar", "agregarOk", "agregarError",
              "yaExiste", "reemplazar")
    for idioma in ("es", "en", "pt"):
        dic = json.loads((RAIZ / "frontend" / "lib" / "locales" / f"{idioma}.json").read_text(encoding="utf-8"))["diccionario"]
        for clave in claves:
            assert dic.get(clave), f"{idioma}: falta diccionario.{clave}"
    es = json.loads((RAIZ / "frontend" / "lib" / "locales" / "es.json").read_text(encoding="utf-8"))["diccionario"]
    assert "agregá un SKU" in es["empty"]


def test_el_servidor_ya_acepta_el_alta_por_el_mismo_patch():
    """upsert_sku_descripcion inserta si el SKU no existe: no hace falta otra ruta."""
    fuente = (RAIZ / "backend" / "app" / "services" / "cenefas" / "convertidor.py").read_text(encoding="utf-8")
    i = fuente.index("async def upsert_sku_descripcion(")
    cuerpo = fuente[i:i + 3000]
    assert "pg_insert(SkuDescripcion)" in cuerpo and "on_conflict_do_update" in cuerpo
