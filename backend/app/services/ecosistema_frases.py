"""Ecosistema conectado, etapa 3 (pizarra #59): «¿Qué lo explica?» y Valentina lo dicen en una frase (30/12/2026).

Ivan (28/12/2026): «que sepa que este mes hubo X acciones de X cosas y que, al analizar Clientes VIP, nos dé la
respuesta: acá a los VIP les sirvió esa promo porque tenía descuento en productos que compran normalmente, o acá estuvo
flojo contra el período anterior porque hubo tal acción». La etapa 2 (ecosistema_cruce.py) cruza las acciones del mes
con la venta VIP; acá ese cruce se vuelve frases, siempre con el número y de dónde sale. Se arman en código, sin IA: así
salen siempre iguales y se pueden comprobar (tests/test_ecosistema_frases.py). Las leen:
- «¿Qué lo explica?» en Clientes VIP: GET /ecosistema/cruce trae `frases` (se arman con cada pedido, nada guardado: si
  cambian el Calendario, las acciones VIP o los precios, la frase cambia con ellos);
- Valentina en su rutina (`vip_api.py cruce`, skill clientes-vip-analisis), con su cuenta;
- Valentina en el chat de Clientes VIP (la herramienta acciones_del_mes de valentina_vip.py), con la cuenta de quien
  le escribe.

Qué frases y en qué orden (cuántas de cada una, en las constantes de abajo):
1. «el_mes»: cuántas acciones hubo y de qué (las del Calendario, las de Clientes VIP y las campañas de la competencia)
   y cómo vino la venta VIP de las secciones contra el mismo mes del año anterior.
2. «seccion»: las secciones que más se separaron del resto de las secciones (más que lo que se separan solas: la vara
   de la etapa 2, ec.comparar), con lo que coincidió: nuestras acciones del mes, la del año anterior que este año no se
   repitió y las campañas de la competencia; o que no coincidió ninguna. Si ninguna se separó, lo dice con la que más se
   movió.
3. «accion»: las acciones que movieron la venta de sus secciones (o contra su grupo de control) y que no se nombraron en
   una sección: primero las nuestras, después las campañas de la competencia.
4. «no_se_repitio»: la acción del Calendario del año anterior que este año no se repitió (el mismo nombre sin números),
   con cómo vino la venta de sus secciones.
5. «productos»: los productos de las listas a los que la competencia les cambió el precio, si se separaron de los que
   no cambiaron.
6. «no_se_nota»: nuestras acciones con descuento (o medidas con su grupo de control) que no movieron nada. Solo esas:
   que no se note una acción sin descuento no dice nada.
Sin la venta de alguno de los dos meses, una sola frase («sin_datos») con el motivo.

Cada frase: {"tipo", "texto", "de_donde", "seccion" (o None), "acciones" (los títulos que nombra), "veredicto"
(«arriba», «abajo», «parejo» o None)}. Todo agregado: ningún dato de un cliente.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.services import ecosistema_cruce as ec
from app.services.clientes_vip_eventos import normal

TIPOS = ("el_mes", "seccion", "accion", "no_se_repitio", "productos", "no_se_nota", "sin_datos")
# Cuántas de cada una (las que más pesan primero): «¿Qué lo explica?» tiene que leerse en un minuto.
SECCIONES_POR_SENTIDO = 2   # las que más subieron y las que más bajaron
ACCIONES = 3
NO_SE_REPITIO = 2
NO_SE_NOTA = 2
# Cuántos títulos se nombran en una frase (««A», «B» y 3 más»), y cuántas categorías del archivo en «de dónde sale».
TITULOS = 2
CATEGORIAS = 4

_DE_FUENTE = {"calendario": "del Calendario", "vip": "de Clientes VIP", "competencia": "de la competencia"}
SIN_DATOS_DE_DONDE = "La venta VIP de cada mes por categoría, de la carga de Clientes VIP."


# ---------------------------------------------------------------------------
# Cómo se escriben los números (como en Uruguay: coma decimal, punto de miles)
# ---------------------------------------------------------------------------

def _uno(x: float) -> str:
    return f"{abs(x):.1f}".replace(".", ",")


def _pct(x: float) -> str:
    """«+30,0 %» o «−4,7 %». Pura."""
    return f"{ec._puntos(x)} %"


def cambio(x: float) -> str:
    """«subió 30,0 %», «bajó 4,7 %» o «quedó igual». Pura."""
    if abs(x) < 0.05:
        return "quedó igual"
    return f"{'subió' if x > 0 else 'bajó'} {_uno(x)} %"


def _pts(x: float) -> str:
    """«6,6 puntos más» o «6,6 puntos menos». Pura."""
    return f"{_uno(x)} puntos {'más' if x >= 0 else 'menos'}"


def _plata(n: float) -> str:
    """«$ 1.234» o «−$ 10». Pura."""
    return ("−" if n < 0 else "") + "$ " + ec._miles(n)


def cuantas(n: int, una: str, varias: str) -> str:
    return f"{ec._miles(n)} {una if n == 1 else varias}"


def enumerar(cosas: list[str], y: str = "y") -> str:
    """«a», «a y b», «a, b y c». Pura."""
    if len(cosas) <= 1:
        return cosas[0] if cosas else ""
    return f"{', '.join(cosas[:-1])} {y} {cosas[-1]}"


def titulos(nombres: list[str], maximo: int = TITULOS) -> str:
    """«A», «A» y «B», o «A», «B» y 3 más. Pura."""
    vistos = list(dict.fromkeys(nombres))
    con = [f"«{t}»" for t in vistos[:maximo]]
    if len(vistos) > maximo:
        return f"{', '.join(con)} y {len(vistos) - maximo} más"
    return enumerar(con)


def _mayuscula(texto: str) -> str:
    return texto[:1].upper() + texto[1:]


def _mes(aaaa_mm: str) -> str:
    return ec.mes_en_texto(aaaa_mm)


def _frase(tipo: str, texto: str, de_donde: str | None, *, seccion: str | None = None, acciones=(),
           veredicto: str | None = None) -> dict:
    return {"tipo": tipo, "texto": texto, "de_donde": de_donde, "seccion": seccion, "acciones": list(acciones),
            "veredicto": veredicto}


# ---------------------------------------------------------------------------
# Lo que se lee del cruce
# ---------------------------------------------------------------------------

def _fuentes(cruce: dict) -> list[str]:
    """Las fuentes de acciones que entraron al cruce (las que la persona ve). Sin `fuentes` (el cruce puro), todas."""
    ve = cruce.get("fuentes")
    return [f for f in ("calendario", "vip", "competencia") if ve is None or f in ve]


def _ninguna(fuentes: list[str]) -> str:
    """«no coincidió con ninguna acción del Calendario, de Clientes VIP ni de la competencia». Pura."""
    nombres = [_DE_FUENTE[f] for f in fuentes]
    if not nombres:
        return "no coincidió con ninguna acción"
    if len(nombres) == 1:
        return f"no coincidió con ninguna acción {nombres[0]}"
    return f"no coincidió con ninguna acción {', '.join(nombres[:-1])} ni {nombres[-1]}"


def _ventas(cruce: dict) -> tuple[list[str], dict[str, float], dict[str, float]]:
    secs = cruce.get("secciones") or []
    return ([s["seccion"] for s in secs], {s["seccion"]: s["venta"] for s in secs},
            {s["seccion"]: s["venta_antes"] for s in secs})


def contra_el_resto(secciones: list[str], cruce: dict) -> dict | None:
    """Esas secciones contra el resto de las secciones del cruce (ec.comparar: el crecimiento por día de cada grupo, la
    diferencia en puntos, los pesos contra lo esperado y la vara). None si no queda con qué comparar. Pura."""
    nombres, ahora, antes = _ventas(cruce)
    con = [s for s in secciones if s in ahora]
    resto = [s for s in nombres if s not in con]
    if not con or not resto:
        return None
    return ec.comparar(con, resto, ahora, antes, tuple(cruce["dias"]))


def _de_donde_contra_el_resto(secciones: list[str], x: dict, cruce: dict, *, categorias: list[str] | None = None) -> str:
    mes, ant = _mes(cruce["mes"]), _mes(cruce["anterior"])
    cats = ""
    if categorias:
        cats = f" (en el archivo: {', '.join(categorias[:CATEGORIAS])}{'…' if len(categorias) > CATEGORIAS else ''})"
    return (f"Venta VIP por día de {enumerar(secciones)}{cats} en {mes} contra {ant} ({_pct(x['con']['crecimiento'])}), "
            f"comparada con el resto de las secciones ({_pct(x['sin']['crecimiento'])}): {ec._puntos(x['diferencia'])} "
            f"puntos, {ec._plata(x['pesos'])} contra lo esperado. Se nombra si se separa más de lo que se separan solas "
            f"las otras secciones ({_uno(x['umbral'])} puntos).")


def _contra(f: dict) -> str:
    x = f["comparacion"]
    if x["contra"] == "resto":
        return "el resto de las secciones"
    return "las secciones sin acciones nuestras" if f["lado"] == "nuestras" else "las secciones sin campañas de la competencia"


def _descuento_aparte(f: dict) -> str | None:
    """El descuento de una acción si el nombre no lo dice ya («FyV 30%» ya dice 30%). Pura."""
    d = f.get("descuento")
    if not d:
        return None
    return None if normal(d).replace(" ", "") in normal(f.get("titulo")).replace(" ", "") else d


def _de_que(f: dict) -> str:
    """Lo que va entre paréntesis después del título: las secciones (o «Clientes VIP») y el descuento. Pura."""
    partes = list(f.get("secciones") or []) or (["Clientes VIP"] if f.get("fuente") == "vip" else [])
    if f.get("secciones") and f.get("fuente") == "vip":
        partes = ["Clientes VIP", *partes]
    if d := _descuento_aparte(f):
        partes.append(d)
    return f" ({', '.join(partes)})" if partes else ""


# ---------------------------------------------------------------------------
# Las frases
# ---------------------------------------------------------------------------

def frase_del_mes(cruce: dict) -> dict:
    """«En noviembre 2026 hubo 9 acciones del Calendario, 2 de Clientes VIP y 45 campañas de la competencia en 8
    secciones. La venta VIP de las secciones bajó 3,1 % contra noviembre 2025.» Pura."""
    c = cruce.get("cuantas") or {}
    mes, ant = _mes(cruce["mes"]), _mes(cruce["anterior"])
    partes = []
    if c.get("calendario"):
        partes.append(cuantas(c["calendario"], "acción del Calendario", "acciones del Calendario"))
    if c.get("vip"):
        partes.append(cuantas(c["vip"], "acción de Clientes VIP", "acciones de Clientes VIP"))
    if c.get("competencia"):
        x = cuantas(c["competencia"], "campaña de la competencia", "campañas de la competencia")
        if c.get("secciones_competencia"):
            x += f" en {cuantas(c['secciones_competencia'], 'sección', 'secciones')}"
        partes.append(x)
    texto = f"En {mes} hubo {enumerar(partes)}." if partes else f"En {mes} no hubo acciones para cruzar."
    _, ahora, antes = _ventas(cruce)
    g = ec.crecimiento(sum(ahora.values()), sum(antes.values()), tuple(cruce["dias"])) if ahora else None
    if g is not None:
        texto += f" La venta VIP de las secciones {cambio(g)} contra {ant}."
    de_donde = ["Las acciones son las de «El mes» que entran al cruce (una que se repite, como una promo de cada martes, "
                "cuenta una vez). La venta VIP sale de la carga de Clientes VIP: cada categoría del archivo, sumada en su "
                "sección de Tienda, por día."]
    fuera = cruce.get("fuera") or {}
    if fuera.get("parte"):
        de_donde.append(f"No entra lo que no es producto ({', '.join(fuera.get('categorias') or [])}: el "
                        f"{_uno(fuera['parte'])} % de la venta VIP de {ant}).")
    if fuera.get("parte_reclasificadas"):
        de_donde.append(f"Tampoco las categorías que cambiaron de lugar en el archivo "
                        f"({', '.join(fuera.get('reclasificadas') or [])}: el {_uno(fuera['parte_reclasificadas'])} %).")
    if cruce.get("fuentes") is not None and "calendario" not in cruce["fuentes"]:
        de_donde.append("El Calendario no entra: esta cuenta no lo ve.")
    return _frase("el_mes", texto, " ".join(de_donde))


def frases_de_secciones(cruce: dict, cubiertas: dict[str, set]) -> list[dict]:
    """Las secciones que más se separaron del resto, con lo que coincidió (anota en `cubiertas` las acciones que nombra,
    así no se repiten abajo). Pura."""
    nombres, _, _ = _ventas(cruce)
    if len(nombres) < 2:
        return []
    ant = _mes(cruce["anterior"])
    fuentes = _fuentes(cruce)
    categorias = {s["seccion"]: s.get("categorias") or [] for s in cruce.get("secciones") or []}
    acciones = cruce.get("acciones") or []
    anio_anterior = cruce.get("anio_anterior") or []
    comparadas = [(s, x) for s in nombres if (x := contra_el_resto([s], cruce)) and x["veredicto"] != "sin_datos"]
    if not comparadas:
        return []
    salen = []
    for sentido in ("arriba", "abajo"):
        salen += sorted((sx for sx in comparadas if sx[1]["veredicto"] == sentido),
                        key=lambda sx: -abs(sx[1]["pesos"]))[:SECCIONES_POR_SENTIDO]
    if not salen:
        s, x = max(comparadas, key=lambda sx: abs(sx[1]["diferencia"]))
        texto = (f"Ninguna sección se separó del resto más de lo normal: la que más, {s}, "
                 f"{ec._puntos(x['diferencia'])} puntos contra el resto de las secciones (su venta VIP "
                 f"{cambio(x['con']['crecimiento'])} contra {ant}).")
        return [_frase("seccion", texto, _de_donde_contra_el_resto([s], x, cruce, categorias=categorias.get(s)),
                       seccion=s, veredicto="parejo")]
    salida = []
    for s, x in sorted(salen, key=lambda sx: -abs(sx[1]["pesos"])):
        nuestras = [f for f in acciones if f["lado"] == "nuestras" and s in f["secciones"]]
        no_se_repitieron = [a for a in anio_anterior if not a["se_repitio"] and s in a["secciones"]]
        competencia = next((f for f in acciones if f["fuente"] == "competencia" and f["secciones"] == [s]), None)
        partes = []
        if nuestras:
            partes.append("coincidió con " + titulos([f["titulo"] for f in nuestras]))
        if no_se_repitieron:
            partes.append(f"en {ant} hubo {titulos([a['titulo'] for a in no_se_repitieron])} y este año no")
        if competencia:
            campanas = cuantas(competencia["eventos"], "campaña", "campañas")
            fuertes = f" ({cuantas(competencia['fuertes'], 'fuerte', 'fuertes')})" if competencia.get("fuertes") else ""
            partes.append(f"la competencia tuvo {campanas} en {s}{fuertes}")
        if not partes:
            partes.append(_ninguna(fuentes))
        texto = (f"{s}: la venta VIP {cambio(x['con']['crecimiento'])} contra {ant}, {_pts(x['diferencia'])} que el resto "
                 f"de las secciones ({_pct(x['sin']['crecimiento'])}). {_mayuscula('; '.join(partes))}.")
        # Las medidas con su grupo de control no se dan por dichas: su resultado va en su frase (es lo más firme).
        cubiertas["acciones"].update(f["id"] for f in nuestras + ([competencia] if competencia else [])
                                     if f.get("por") != "control")
        cubiertas["anio_anterior"].update(a["titulo"] for a in no_se_repitieron)
        salida.append(_frase("seccion", texto, _de_donde_contra_el_resto([s], x, cruce, categorias=categorias.get(s)),
                             seccion=s, veredicto=x["veredicto"],
                             acciones=[f["titulo"] for f in nuestras] + [a["titulo"] for a in no_se_repitieron]))
    return salida


def _por_control(f: dict) -> str:
    c = f["control"]
    sirvio = {"arriba": "les sirvió", "abajo": "quedó abajo", "parejo": "no se nota"}[f["veredicto"]]
    quien = f"«{f['titulo']}» (Clientes VIP) {sirvio}"
    if c["sin_montos"] or c["diferencia"] is None:
        sin_montos = "sin montos: uno de los dos grupos tiene menos de 10 clientes"
        if f["veredicto"] == "parejo":
            return f"{quien}: los que la recibieron compraron parecido a su grupo de control ({sin_montos})."
        return f"{quien} contra su grupo de control ({sin_montos})."
    con_rango = c["desde"] is not None and c["hasta"] is not None
    recibieron = cuantas(c["recibieron"], "cliente que la recibió", "clientes que la recibieron")
    if f["veredicto"] == "parejo":
        cero = (f" (la diferencia por mes va de {_plata(c['desde'])} a {_plata(c['hasta'])}: puede ser cero)"
                if con_rango else "")
        return f"{quien}: los {recibieron} compraron parecido a su grupo de control{cero}."
    mas = "más" if f["veredicto"] == "arriba" else "menos"
    rango = f" (entre {_plata(c['desde'])} y {_plata(c['hasta'])})" if con_rango else ""
    return f"{quien}: los {recibieron} compraron {_plata(abs(c['diferencia']))} {mas} por mes que su grupo de control{rango}."


def _por_categorias(f: dict, ant: str) -> str:
    x = f["comparacion"]
    secs = enumerar(x["secciones_con"])
    if f["fuente"] == "competencia":
        return (f"Donde la competencia tuvo {cuantas(f['eventos'], 'campaña', 'campañas')} ({secs}), la venta VIP "
                f"{cambio(x['con']['crecimiento'])} contra {ant}, {_pts(x['diferencia'])} que en {_contra(f)} "
                f"({_pct(x['sin']['crecimiento'])}).")
    quien = f"«{f['titulo']}»{_de_que(f)}"
    if f["veredicto"] == "parejo":
        return (f"{quien} no se nota: la venta VIP de {secs} {cambio(x['con']['crecimiento'])} contra {ant}, "
                f"{ec._puntos(x['diferencia'])} puntos contra {_contra(f)} ({_pct(x['sin']['crecimiento'])}): menos de lo "
                f"que se separan solas las secciones ({_uno(x['umbral'])} puntos).")
    sirvio = "les sirvió a los VIP" if f["veredicto"] == "arriba" else "quedó abajo"
    texto = (f"{quien} {sirvio}: la venta VIP de {secs} {cambio(x['con']['crecimiento'])} contra {ant}, "
             f"{_pts(x['diferencia'])} que {_contra(f)} ({_pct(x['sin']['crecimiento'])}).")
    if f.get("comparte_con"):
        otras = cuantas(f["comparte_con"], "acción nuestra más", "acciones nuestras más")
        texto += f" En {secs} hubo {otras}: el número es de todas juntas."
    return texto


def _de_donde_de_la_fila(f: dict, ant: str) -> str | None:
    d = f.get("de_donde")
    if d and f.get("por") == "categorias" and f["lado"] == "nuestras" and f.get("antes_tambien"):
        d += f" En {ant} también hubo {cuantas(f['antes_tambien'], 'acción', 'acciones')} en esas secciones."
    return d


def frases_de_acciones(cruce: dict, cubiertas: dict[str, set]) -> list[dict]:
    """Las acciones que movieron la venta (arriba o abajo) y no se nombraron en una sección: primero las nuestras (con
    grupo de control, manda el control), después las campañas de la competencia. Pura."""
    ant = _mes(cruce["anterior"])
    filas = [f for f in cruce.get("acciones") or []
             if f["veredicto"] in ("arriba", "abajo") and f["id"] not in cubiertas["acciones"]]
    filas.sort(key=lambda f: f["lado"] != "nuestras")   # estable: dentro de cada lado, el orden del cruce
    salida = []
    for f in filas[:ACCIONES]:
        texto = _por_control(f) if f["por"] == "control" else _por_categorias(f, ant)
        cubiertas["acciones"].add(f["id"])
        salida.append(_frase("accion", texto, _de_donde_de_la_fila(f, ant), veredicto=f["veredicto"],
                             seccion=f["secciones"][0] if len(f["secciones"]) == 1 else None, acciones=[f["titulo"]]))
    return salida


def frases_de_lo_que_no_se_repitio(cruce: dict, cubiertas: dict[str, set]) -> list[dict]:
    """Las acciones del Calendario del año anterior que este año no se repitieron, con cómo vino la venta de sus
    secciones contra el resto: primero las que quedaron abajo (lo que más explica), después por los pesos. Las que no
    nombran una sección, juntas en una frase (no se pueden separar del resto). Pura."""
    mes, ant = _mes(cruce["mes"]), _mes(cruce["anterior"])
    nombres, _, _ = _ventas(cruce)
    faltaron = [a for a in cruce.get("anio_anterior") or []
                if not a["se_repitio"] and a["titulo"] not in cubiertas["anio_anterior"]]
    con_numero = []
    for a in faltaron:
        secs = [s for s in a["secciones"] if s in nombres]
        if secs and (x := contra_el_resto(secs, cruce)) and x["veredicto"] != "sin_datos":
            con_numero.append((a, secs, x))
    con_numero.sort(key=lambda t: (t[2]["veredicto"] != "abajo", -abs(t[2]["pesos"])))
    salida = []
    for a, secs, x in con_numero[:NO_SE_REPITIO]:
        en = enumerar(secs)
        otra = (f" (este año, en {en} hubo {titulos(a['este_anio_en_sus_secciones'])})"
                if a.get("este_anio_en_sus_secciones") else "")
        venta = f"la venta VIP de {en} {cambio(x['con']['crecimiento'])}"
        if x["veredicto"] == "abajo":
            cuerpo = f"{venta}, {_pts(x['diferencia'])} que el resto de las secciones ({_pct(x['sin']['crecimiento'])})."
        elif x["veredicto"] == "arriba":
            cuerpo = (f"{venta}, {_pts(x['diferencia'])} que el resto de las secciones ({_pct(x['sin']['crecimiento'])}): "
                      f"no se extrañó.")
        else:
            cuerpo = (f"{venta}, como el resto de las secciones ({_pct(x['sin']['crecimiento'])}): no se nota que haya "
                      f"faltado.")
        texto = f"En {ant} hubo «{a['titulo']}» en {en} y este año no{otra}: {cuerpo}"
        de_donde = (f"El Calendario de {ant} y el de {mes}: «{a['titulo']}» no aparece este año (se compara el nombre sin "
                    f"números). {_de_donde_contra_el_resto(secs, x, cruce)}")
        cubiertas["anio_anterior"].add(a["titulo"])
        salida.append(_frase("no_se_repitio", texto, de_donde, seccion=secs[0] if len(secs) == 1 else None,
                             veredicto=x["veredicto"], acciones=[a["titulo"]]))
    sin_seccion = [a["titulo"] for a in faltaron if not a["secciones"]]
    if sin_seccion:
        texto = (f"En {ant} también hubo {titulos(sin_seccion)} sin una sección (toda la tienda o un envío) y este año "
                 f"no: no se pueden separar del resto de la venta.")
        salida.append(_frase("no_se_repitio", texto, f"El Calendario de {ant} y el de {mes} (se compara el nombre sin "
                                                     "números).", acciones=sin_seccion))
    return salida


def frases_de_productos(cruce: dict) -> list[dict]:
    """Los productos de las listas a los que la competencia les cambió el precio, solo si su venta VIP se separó de la
    de los que no cambiaron. Pura."""
    p = cruce.get("productos")
    if not p or not p.get("disponible"):
        return []
    ant = _mes(cruce["anterior"])
    salida = []
    for g in p.get("grupos") or []:
        x = g.get("comparacion")
        if not x or g["veredicto"] not in ("arriba", "abajo"):
            continue
        verbo = "bajó" if g["grupo"] == "bajo" else "subió"
        texto = (f"La competencia {verbo} el precio de {cuantas(g['con_cambio'], 'producto', 'productos')} de las listas: "
                 f"la venta VIP de esos productos {cambio(x['con']['crecimiento'])} contra {ant}, {_pts(x['diferencia'])} "
                 f"que la de los que no cambiaron ({_pct(x['sin']['crecimiento'])}).")
        de_donde = (f"Venta VIP por día de los {ec._miles(x['con']['n'])} productos con cambios que los VIP compraron los "
                    f"dos meses, contra los {ec._miles(x['sin']['n'])} de las mismas listas sin cambios: "
                    f"{ec._puntos(x['diferencia'])} puntos, {ec._plata(x['pesos'])} contra lo esperado. Se nombra si se "
                    f"separa más de {_uno(x['umbral'])} puntos.")
        salida.append(_frase("productos", texto, de_donde, veredicto=g["veredicto"]))
    return salida


def frases_de_lo_que_no_se_nota(cruce: dict, cubiertas: dict[str, set]) -> list[dict]:
    """Nuestras acciones con descuento (o medidas con su grupo de control) que no movieron nada. Pura."""
    ant = _mes(cruce["anterior"])
    filas = [f for f in cruce.get("acciones") or []
             if f["lado"] == "nuestras" and f["veredicto"] == "parejo" and f["id"] not in cubiertas["acciones"]
             and (f["por"] == "control" or f.get("descuento"))]
    salida = []
    for f in filas[:NO_SE_NOTA]:
        texto = _por_control(f) if f["por"] == "control" else _por_categorias(f, ant)
        cubiertas["acciones"].add(f["id"])
        salida.append(_frase("no_se_nota", texto, _de_donde_de_la_fila(f, ant), veredicto="parejo",
                             seccion=f["secciones"][0] if len(f["secciones"]) == 1 else None, acciones=[f["titulo"]]))
    return salida


def frases(cruce: dict) -> list[dict]:
    """Las frases del cruce de un mes (lo que devuelve ecosistema_cruce.cruce_del_mes, o `cruzar` con lo que haya), en
    el orden de arriba. Sin la venta de alguno de los dos meses, la del motivo. Pura."""
    if cruce.get("disponible") is False:
        return [_frase("sin_datos", cruce.get("motivo") or "Este mes todavía no se puede cruzar.", SIN_DATOS_DE_DONDE)]
    cubiertas: dict[str, set] = {"acciones": set(), "anio_anterior": set()}
    return [frase_del_mes(cruce), *frases_de_secciones(cruce, cubiertas), *frases_de_acciones(cruce, cubiertas),
            *frases_de_lo_que_no_se_repitio(cruce, cubiertas), *frases_de_productos(cruce),
            *frases_de_lo_que_no_se_nota(cruce, cubiertas)]


async def cruce_con_frases(db: AsyncSession, usuario, mes: date) -> dict:
    """El cruce del mes (con lo que la persona ve de cada fuente) y sus frases. Se arma con cada pedido: nada guardado."""
    datos = await ec.cruce_del_mes(db, usuario, mes)
    datos["frases"] = frases(datos)
    return datos
