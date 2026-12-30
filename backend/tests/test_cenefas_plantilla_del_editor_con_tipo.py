"""Una plantilla armada en el editor aparece al hacer cenefas (H-043).

El editor (/materiales/cenefas/v2) guardaba la plantilla sin categoría: «Template creado», pero en Cenefas → Elegir
plantillas, que lista las de UN tipo de cenefa (GET /templates?category=<tipo>), salía «Todavía no hay plantillas
guardadas». Ahora el editor pide el tipo de cenefa, lo manda al guardar y sin tipo no guarda; una plantilla vieja sin
tipo se arregla eligiéndolo y guardando (PUT con category).
"""
import pathlib

RAIZ = pathlib.Path(__file__).resolve().parents[2]
EDITOR = RAIZ / "frontend" / "app" / "(dashboard)" / "materiales" / "cenefas" / "v2" / "page.tsx"


def _codigo(ruta: pathlib.Path) -> str:
    return "\n".join(l for l in ruta.read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("//"))


def test_el_editor_manda_el_tipo_al_crear_y_al_actualizar():
    editor = _codigo(EDITOR)
    assert editor.count("{ ...template, category: elegido }") == 2, "Guardar y «Guardar y Generar» mandan el tipo"
    assert "faltaElTipo(tipo)" in editor and "toast.error(FALTA_EL_TIPO)" in editor, "sin tipo no se guarda"
    assert 'useState<string | null>(() => searchParams.get("destino"))' in editor, "con ?destino= ya viene elegido"
    assert "setCategoria(data.category ?? null)" in editor, "al abrir una plantilla se ve su tipo"
    assert "cenefasV2Api.listDestinos(mundo)" in editor, "los tipos son los del mundo"


def test_el_selector_de_plantillas_lista_por_tipo():
    """La razón de que haga falta: Elegir plantillas filtra por el tipo de cenefa."""
    picker = _codigo(RAIZ / "frontend" / "components" / "cenefas" / "rompeprecios" / "TemplatePickerModal.tsx")
    assert "cenefasV2Api.listTemplates({ category })" in picker


def test_crear_y_actualizar_guardan_la_categoria():
    rutas = (RAIZ / "backend" / "app" / "api" / "routes" / "cenefas_v2.py").read_text(encoding="utf-8")
    crear = rutas[rutas.index("async def create_template("):rutas.index("async def get_template(")]
    assert 'category=payload.get("category")' in crear
    actualizar = rutas[rutas.index("async def update_template("):rutas.index("async def rename_template(")]
    assert 'tmpl.category = payload.get("category")' in actualizar


def test_el_texto_dice_por_que():
    tipo = (RAIZ / "frontend" / "lib" / "cenefas" / "tipoDePlantilla.ts").read_text(encoding="utf-8")
    assert "sin el tipo no aparece al hacer cenefas" in tipo
