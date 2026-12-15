"""Lo que tiene que cumplir la PANTALLA de la validación de RRSS.

Se lee el fuente del frontend como texto, igual que hace test_factor_voladita
con las reglas de medición, y por el mismo motivo: no necesita Node, ni build,
ni que el frontend esté instalado, y corre con el resto de la suite del backend
(el frontend no tiene suite de JS).

Los casos que fija:
  - la zona de arrastrar la FUENTE valida, como la de las placas;
  - ningún texto que se muestra en las dos fuentes nombra al mailing;
  - el progreso dice el mismo número que marca la barra, y no llega a 100 %
    antes de que el cierre conteste.
Y desde el 26/11/2026: la lista es «Las de hoy» (no hay historial: cada
validación se borra sola a las 24 horas) y una que ya se borró dice por qué.
Y desde el 15/12/2026: las placas las revisa Ramiro, del Escuadrón Lechuza (con
su cara de la oficina); la mascota de antes ya no está en la pantalla.

SI UN TEST DE ACÁ FALLA no hay que "arreglar el test": volvió el bug.
"""
from __future__ import annotations

import json
import pathlib
import re

import pytest

# backend/tests/ -> backend/ -> raíz del repo
_RAIZ = pathlib.Path(__file__).resolve().parents[2]
_FRONT = _RAIZ / "frontend"
_RRSS = _FRONT / "components" / "rrss"
_LOCALES = _FRONT / "lib" / "locales"

_UPLOAD = _RRSS / "UploadStep.tsx"
_REVIEW = _RRSS / "ReviewStep.tsx"
_BADGE = _RRSS / "RamiroBadge.tsx"
_PROGRESO = _RRSS / "RamiroProgreso.tsx"
_PAGINA = _FRONT / "app" / "(dashboard)" / "redes-sociales" / "validacion" / "page.tsx"

_IDIOMAS = ("es", "en", "pt")


def _texto(ruta: pathlib.Path) -> str:
    assert ruta.exists(), f"se movió {ruta}"
    return ruta.read_text(encoding="utf-8")


def _rrss(idioma: str) -> dict:
    return json.loads(_texto(_LOCALES / f"{idioma}.json"))["rrss"]


# ---------------------------------------------------------------- (7) la zona de arrastre

def test_la_zona_de_arrastrar_la_fuente_valida_el_archivo():
    """Arrastrabas un .docx, entraba, se habilitaba Validar y el backend
    contestaba "No pude abrir el archivo como imagen" — un mensaje sobre
    imágenes, para un Word, en un panel que se llama "Mailing o planilla". Era
    el único lugar donde la lista única de tipos no se aplicaba."""
    src = _texto(_UPLOAD)
    assert "export function aceptaFuente" in src
    assert "elegirFuente(e.dataTransfer.files?.[0])" in src
    # La fuente entra por UNA sola puerta: si aparece un segundo `onMailing(...)`
    # es que alguien volvió a saltearse la validación.
    assert src.count("onMailing(") == 1, "hay más de un camino para cargar la fuente"
    assert "onMailing(f);" in src.split("const elegirFuente")[1].split("};")[0]


def test_el_tamano_maximo_no_esta_escrito_en_la_pantalla():
    """Los MB salen del mismo JSON que usa el backend para rechazar
    (app/data/rrss_archivos.json), igual que los tipos de archivo. Escritos a
    mano de este lado vuelve el bug de aceptar en un lado lo que el otro
    rechaza."""
    visto = False
    for ruta in (_UPLOAD, _REVIEW, _PAGINA):
        for linea in _texto(ruta).splitlines():
            if not re.search(r"1024\s*\*\s*1024|\bMB\b", linea):
                continue
            visto = True
            assert "max_mb" in linea or "{{max}}" in linea, f"{ruta.name}: {linea.strip()}"
    assert visto, "el barrido no encontró dónde se mira el tamaño: se movió el código?"


# ---------------------------------------------------------------- (8) hablar del mailing

def test_ninguna_frase_de_ramiro_nombra_al_mailing():
    """Las frases rotan en las DOS fuentes: "... está revisando el mailing sin
    apurarse" aparecía mientras leía una planilla."""
    for idioma in _IDIOMAS:
        assert _rrss(idioma)["ramiro"]["frases"], idioma
        for frase in _rrss(idioma)["ramiro"]["frases"]:
            assert "mailing" not in frase.lower(), (idioma, frase)


def test_los_textos_que_valen_para_las_dos_fuentes_no_nombran_al_mailing():
    """El nombre de la fuente se pasa como variable ({{fuente}}) y sale de
    correccion.nombre_de_la_fuente del otro lado: "la planilla" o "el mailing",
    escrito en UN solo lugar por lado."""
    for idioma in _IDIOMAS:
        rrss = _rrss(idioma)
        assert "{{fuente}}" in rrss["todoCoincide"]
        assert "{{fuente}}" in rrss["coincideLoQueDicta"]
        # el que mandaba a mirar un mailing que no existe cuando falla una planilla
        assert "errorMailing" not in rrss
        assert "mailing" not in rrss["errorFuente"].lower()
        assert "mailing" not in rrss["legalAlcoholVacio"].lower()


def test_los_tres_idiomas_dicen_las_mismas_claves():
    """Una clave que existe en es y no en en/pt sale en pantalla como el nombre
    de la clave."""
    claves = {idioma: set(_rrss(idioma)) for idioma in _IDIOMAS}
    assert claves["en"] == claves["es"] and claves["pt"] == claves["es"]


def test_la_columna_de_la_fuente_se_llama_como_la_fuente():
    """En el panel de una placa en espera decía "El mailing" fijo, aunque se
    estuviera validando contra una planilla."""
    src = _texto(_REVIEW)
    assert src.count('t("rrss.elMailing")') == 0
    assert src.count('fuenteEsPlanilla(v) ? "rrss.laPlanilla" : "rrss.elMailing"') >= 2


# ---------------------------------------------------------------- (15/12) quien revisa es Ramiro

def test_las_placas_las_revisa_ramiro():
    """Ivan (15/12/2026): CatTi ya no está; la validación la heredó Ramiro, el
    tester del Escuadrón Lechuza, y los viejos se borran. En la pantalla va su
    cara de la oficina (la misma que en el Escuadrón), y ni el código ni los
    textos vuelven a nombrar a la mascota de antes."""
    assert not (_RRSS / "CatTiMascota.tsx").exists(), "volvió la mascota de antes"
    assert 'clave="ramiro"' in _texto(_BADGE) and 'clave="ramiro"' in _texto(_PROGRESO)
    for ruta in (*sorted(_RRSS.glob("*.ts*")), _PAGINA):
        assert "catti" not in _texto(ruta).lower(), ruta.name
    for idioma in _IDIOMAS:
        assert "catti" not in json.dumps(_rrss(idioma), ensure_ascii=False).lower(), idioma


def test_ramiro_trabajando_respeta_el_movimiento_reducido():
    """Mientras trabaja, su baldosita late y en la barra trota; si la persona
    pidió menos movimiento, las dos cosas se quedan quietas."""
    badge = _texto(_BADGE)
    assert "animate-pulse" in badge and "motion-reduce:animate-none" in badge
    assert "prefers-reduced-motion: reduce" in _texto(_PROGRESO)


# ---------------------------------------------------------------- (15) el progreso

def test_el_texto_del_progreso_dice_el_mismo_numero_que_la_barra():
    """Decía "revisando la placa 4 de 10" con la barra en 3/10. Y con PARALELO=3
    en realidad estaba revisando la 4, la 5 y la 6."""
    src = _texto(_REVIEW)
    assert "progreso.hechas + 1" not in src
    assert 't("rrss.revisando", { hechas: progreso.hechas, total: progreso.total })' in src
    assert "rrss.revisandoAhora" in src and "enVuelo" in src
    for idioma in _IDIOMAS:
        assert "{{hechas}}" in _rrss(idioma)["revisando"]
        assert "{{count}}" in _rrss(idioma)["revisandoAhora"]


def test_la_barra_no_llega_a_cien_antes_de_que_el_cierre_conteste():
    """El cierre (adaptaciones y CTA del lote) es un paso más, y puede fallar:
    marcar 100 % mientras todavía no contestó es decir que terminó algo que no
    terminó."""
    src = _texto(_REVIEW)
    assert "progreso.total + 1" in src
    assert "<BarraRamiro hechas={pasosHechos} total={pasosTotales}" in src
    assert "<BarraRamiro hechas={progreso.hechas} total={progreso.total}" not in src


@pytest.mark.parametrize("fase, hechas, total, tope", [
    ("validando", 3, 10, 30.0),   # 3 de 11 pasos
    ("cerrando", 10, 10, 95.0),   # todas las placas, pero el cierre no contestó
])
def test_el_porcentaje_de_la_barra(fase, hechas, total, tope):
    """La misma cuenta que hace la pantalla, para que el número quede fijado acá
    y no solo en un .tsx que nadie corre."""
    pct = hechas / (total + 1) * 100
    assert pct <= tope
    assert (fase == "cerrando") == (pct > 90)


# ---------------------------------------------------------------- (D) la regla del archivo único, entera

def test_las_placas_tambien_tienen_tamano_maximo():
    """El JSON trae max_mb para las placas y la pantalla lo recibía en
    GET /rrss/config, pero el navegador no lo miraba: solo chequeaba el tamaño
    de la FUENTE. Arrastrabas una carpeta con placas de 40 MB, la pantalla las
    aceptaba todas y el backend las tiraba de a una con la barra corriendo."""
    src = _texto(_UPLOAD)
    filtro = src.split("export function crearPlacasLocales")[1].split("\n}")[0]
    assert "tipo.max_mb * 1024 * 1024" in filtro, "las placas no miran el tamaño máximo"
    # y lo que queda afuera se DICE, con nombre y apellido: no se descarta en silencio
    assert "pesadas.push(file.name)" in filtro
    assert 't("rrss.placasMuyPesadas"' in src and "{errorPlacas}" in src


def test_el_tope_de_filas_de_la_planilla_se_muestra_y_no_se_escribe():
    """Mismo criterio que los MB y los tipos: el número vive en
    app/data/rrss_archivos.json y la pantalla lo muestra desde ahí."""
    src = _texto(_UPLOAD)
    assert "tipos.fuentes.planilla.max_filas" in src
    for idioma in _IDIOMAS:
        assert "{{max}}" in _rrss(idioma)["planillaTope"]


# ---------------------------------------------------------------- (E) la tira que no se pudo dibujar

def test_la_tira_de_la_planilla_no_se_pide_prestada_del_mailing():
    """Con planilla la evidencia es la tira de la fila, y viaja con la placa
    (`recorte_fuente`): se dibuja al emparejar y no una por fila del archivo.
    Si no se pudo dibujar se dice ahí mismo, con un texto que no habla de
    recortar un mailing que no existe."""
    src = _texto(_REVIEW)
    planilla_branch = src.split("if (fuenteEsPlanilla(v)) {")[1].split("\n  }")[0]
    assert "img.recorte_fuente ?? item.recorte" in planilla_branch
    assert 't("rrss.sinTira")' in planilla_branch
    assert "rrss.sinRecorte" not in planilla_branch
    for idioma in _IDIOMAS:
        assert "mailing" not in _rrss(idioma)["sinTira"].lower()


# ---------------------------------------------------------------- (F) los tres contadores de la lectura

def test_la_pantalla_muestra_las_filas_juntadas():
    """`filas_juntadas` viajaba en la API y estaba tipado en api.ts, pero no se
    pintaba en ningún lado: la pantalla mostraba filas_leidas y filas_ignoradas
    nada más. Es el contador que delata que el motor entendió el archivo de otra
    manera que la persona ("30 filas con producto" en un archivo de 90), así que
    va al lado de los otros dos."""
    src = _texto(_REVIEW)
    assert "filas_juntadas" in src, "la pantalla no muestra filas_juntadas"
    assert 't("rrss.planillaJuntadas"' in src
    for idioma in _IDIOMAS:
        assert "{{count}}" in _rrss(idioma)["planillaJuntadas"]


def test_el_tope_de_la_pantalla_habla_de_lo_mismo_que_el_backend():
    """El tope cuenta PRODUCTOS (un listado en formato largo trae varias filas
    por producto): la pantalla no puede seguir prometiendo "hasta 1000 filas"
    mientras el backend acepta 1.050 filas de 350 productos."""
    for idioma in _IDIOMAS:
        texto = _rrss(idioma)["planillaTope"].lower()
        assert "filas" not in texto and "rows" not in texto and "linhas" not in texto, texto


# ---------------------------------------------------------------- (22/09) plurales, el artículo de la fuente, las columnas de la planilla

_PLURALES = ("terminado", "pausada", "placasMuyPesadas")


def test_los_plurales_los_hace_el_sistema_de_traducciones():
    """"Listo: 1 placas revisadas", "Faltan 1 placas", "No entraron 1 placas":
    i18next sabe hacer plurales (`_one` / `_other` con `count`), y las tres
    claves lo usan en los tres idiomas."""
    for idioma in _IDIOMAS:
        rrss = _rrss(idioma)
        for clave in _PLURALES:
            assert clave not in rrss, (idioma, clave, "la clave sin sufijo no deja elegir el plural")
            assert f"{clave}_one" in rrss and f"{clave}_other" in rrss, (idioma, clave)
            assert "{{count}}" in rrss[f"{clave}_other"]
            assert "{{count}}" not in rrss[f"{clave}_one"], (idioma, clave, "el singular no lleva el número")
    src = _texto(_REVIEW) + _texto(_UPLOAD)
    for clave in _PLURALES:
        assert f't("rrss.{clave}", {{ count:' in src, clave


def test_la_fuente_se_contrae_adentro_de_las_frases():
    """"Hay más de una fila de El mailing": se interpolaba el TÍTULO de la
    columna adentro de una oración. Cada idioma contrae distinto ("del
    mailing", "no mailing"), así que las formas viven en los JSON."""
    for idioma in _IDIOMAS:
        rrss = _rrss(idioma)
        for forma in ("fuenteNombre", "fuenteDe", "fuenteEn"):
            assert set(rrss[forma]) == {"mailing", "planilla"}, (idioma, forma)
        for texto in (rrss["sinParejaNinguna"], rrss["sinParejaAmbiguo"]):
            assert "{{fuente}}" in texto
            for preposicion in ("de {{fuente}}", "en {{fuente}}", "of {{fuente}}", "in {{fuente}}", "em {{fuente}}"):
                assert preposicion not in texto, (idioma, texto)
    src = _texto(_REVIEW)
    assert 'nombreFuente(t, v, "de")' in src and 'nombreFuente(t, v, "en")' in src
    assert 't("rrss.todoCoincide", { fuente: fuenteEnFrase })' in src
    assert "fuente: fuenteEnFrase, dictados:" in src


def test_la_pantalla_dice_que_busca_ramiro_en_la_planilla():
    """La planilla puede venir de cualquier forma (22/09/2026): la pantalla dice
    QUÉ datos busca Ramiro, sacados de la misma lista que usa él, no nombres de
    columna que haya que respetar."""
    src = _texto(_UPLOAD)
    assert 't("rrss.planillaColumnasNombres"' in src and "tipos.fuentes.planilla.columnas" in src
    for idioma in _IDIOMAS:
        assert "{{columnas}}" in _rrss(idioma)["planillaColumnasNombres"]
    ruta = _RAIZ / "backend" / "app" / "api" / "routes" / "rrss.py"
    assert "planilla.DATOS_QUE_BUSCA" in _texto(ruta)


def test_la_pantalla_muestra_como_leyo_ramiro_la_planilla():
    src = _texto(_RAIZ / "frontend" / "components" / "rrss" / "ReviewStep.tsx")
    assert "planilla.interpretacion" in src and 't("rrss.planillaEntendio")' in src
    for idioma in _IDIOMAS:
        assert _rrss(idioma)["planillaEntendio"]


def test_la_pantalla_dice_que_la_fecha_y_la_leyenda_quedaron_sin_revisar():
    """Con planilla sin VIGENCIA y la fecha vacía en la carga, la fecha no se
    compara (comparador.comparar_elementos) y la pantalla no lo decía."""
    src = _texto(_REVIEW)
    assert 't("rrss.campoFecha")' in src and "v.config?.fecha" in src
    assert 't("rrss.legalAlcohol")' in src and "v.config?.legal_alcohol" in src
    for idioma in _IDIOMAS:
        assert _rrss(idioma)["campoFecha"]


# ---------------------------------------------------------------- (26/11) sin historial

_PALABRAS_DE_HISTORIAL = ("historial", "history", "histórico", "historico")


def test_la_lista_no_promete_un_historial():
    """Desde el 26/11/2026 cada validación se borra sola a las 24 horas (Ivan:
    «no tiene sentido que mantengamos historial de validaciones»). La pestaña
    es «Las de hoy» y un renglón lo dice siempre. Los textos dicen «24» escrito:
    si cambia el valor por defecto del servidor, hay que cambiarlos también."""
    from app.core.config import Settings

    assert Settings.model_fields["RRSS_RETENCION_HORAS"].default == 24
    for idioma in _IDIOMAS:
        rrss = _rrss(idioma)
        for clave in ("tabHistorial", "volverHistorial", "errorHistorial", "historialVacio", "deHoyAviso"):
            texto = rrss[clave].lower()
            assert not any(p in texto for p in _PALABRAS_DE_HISTORIAL), (idioma, clave, rrss[clave])
        assert "24" in rrss["deHoyAviso"] and "24" in rrss["yaNoEsta"], idioma
    assert 't("rrss.deHoyAviso")' in _texto(_RRSS / "Historial.tsx")


def test_una_que_ya_se_borro_dice_por_que_no_esta():
    """Abrir una de la lista (o bajar su Excel) después de que se borró sola
    daba «No se pudo abrir esa validación» o el detalle crudo del servidor.
    Ahora dice que se borran a las 24 horas, en el idioma de la persona, y la
    lista se vuelve a pedir, ya sin ella. Borrarla cuando ya no estaba no
    reemplaza la lista por un error: se saca y listo."""
    pagina = _texto(_PAGINA)
    abrir = pagina.split("async function abrirDelHistorial")[1].split("\n  }\n")[0]
    assert "yaNoEsta(e)" in abrir and 't("rrss.yaNoEsta")' in abrir and "setListaVersion" in abrir
    assert "<Historial key={listaVersion}" in pagina
    assert 'yaNoEsta(e) ? t("rrss.yaNoEsta")' in _texto(_RRSS / "DescargarExcel.tsx")
    borrar = _texto(_RRSS / "Historial.tsx").split("async function borrar")[1].split("\n  }\n")[0]
    assert "if (yaNoEsta(e)) quitar(f.id);" in borrar


def test_en_el_celular_se_llega_a_abrir_una_de_hoy():
    """En el celular (390 px) la tabla de «Las de hoy» no entra entera y la
    tarjeta la cortaba (overflow-hidden): el resultado, «Abrir» y el tacho
    quedaban fuera de la pantalla y no había cómo deslizarla. Justo en la
    lista que dice «Acá podés volver a abrir una». Lo vio Ramiro en el
    navegador el 26/11/2026: «Abrir» en x=499 con la pantalla de 390."""
    src = _texto(_RRSS / "Historial.tsx")
    # El contenedor más cercano a la tabla es el que la deja deslizar.
    contenedor = src.split("<table")[0].rsplit("<div", 1)[1]
    assert "overflow-x-auto" in contenedor, contenedor
    assert "overflow-hidden" not in contenedor, contenedor


def test_el_tacho_va_solo_donde_el_servidor_deja_borrar():
    """H-016 (confirmado por Ramiro en el navegador el 26/11/2026): el tacho
    aparecía en las validaciones de todas las personas y, al tocarlo en una
    ajena, el 403 reemplazaba la lista entera por «No se pudieron cargar las
    validaciones de hoy», que encima era falso: la lista había cargado. Ahora
    el tacho va donde dice el servidor (puede_borrar) y un borrado rechazado
    avisa por qué sin tocar la lista. El servidor lo cuida
    test_rrss_borrar_lo_propio.py."""
    src = _texto(_RRSS / "Historial.tsx")
    assert "puedeBorrar && f.puede_borrar !== false &&" in src
    borrar = src.split("async function borrar")[1].split("\n  }\n")[0]
    assert "setError" not in borrar, "un borrado que falla no puede reemplazar la lista por el error de carga"
    assert 't(prohibido ? "rrss.borrarSoloQuienLaCreo" : "rrss.errorBorrar")' in borrar
    for idioma in _IDIOMAS:
        rrss = _rrss(idioma)
        assert rrss["borrarSoloQuienLaCreo"] and rrss["errorBorrar"], idioma
    assert "puede_borrar?: boolean" in _texto(_FRONT / "lib" / "api.ts")


def test_si_se_borra_mientras_se_valida_lo_dice_una_vez_y_no_promete_nada():
    """Una validación se puede borrar mientras se valida: dura 24 horas y
    «Reintentar» puede llegar al otro día, o quien la creó la borra desde otra
    pestaña. Lo vio Ramiro en el navegador (26/11/2026): cada placa quedaba
    marcada con el error del servidor, en castellano aunque la pantalla
    estuviera en inglés, y al final decía «El servidor dejó de responder.
    Faltan 0 placas. Lo que ya se revisó quedó guardado. Apretá Reintentar»,
    con un Reintentar y un Excel que ya no podían andar. Ahora un 404 frena
    todo, se dice una vez en el idioma de la persona y se vuelve a la carga
    con los mismos archivos."""
    pagina = _texto(_PAGINA)
    ejecutar = pagina.split("const ejecutar = useCallback(")[1].split("}, [t]);")[0]
    trabajador = ejecutar.split("const trabajador = async () => {")[1].split("await Promise.all(")[0]
    assert "if (yaNoEsta(e))" in trabajador and "borrada = true" in trabajador
    assert "!borrada" in trabajador, "con la validación borrada no se manda ninguna placa más"
    despues = ejecutar.split("await Promise.all(")[1]
    assert despues.index("if (borrada)") < despues.index("if (caido)"), "no hay nada que reintentar"
    cierre = despues.split("rrssApi.cerrar(validacionId)")[1]
    assert cierre.index("if (yaNoEsta(e))") < cierre.index('fase: "pausada"')
    al_final = ejecutar.split("const yaNoEstaMas")[1].split("};")[0]
    assert 'toast.error(t("rrss.yaNoEsta"))' in al_final
    assert 'setFase("cargar")' in al_final and "setProgreso(null)" in al_final
