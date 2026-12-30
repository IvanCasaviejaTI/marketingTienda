"""Clientes VIP, etapa 4: cuánto rindió una acción contra su grupo de control (Carolina Andreani y Emilia Perdomo,
Fidelidad, 22/12/2026: «Registrar cada acción con su grupo de control y que la plataforma mida el resultado al mes
siguiente»).

Puro: sin base y sin numpy (la API no lo importa). app/services/clientes_vip_acciones.py trae de la base las sumas
de cada grupo (una consulta SQL que agrega: dos filas) y guarda lo que sale de acá.

Cuándo se mide. Los datos son por mes (vip_cliente_mes), así que hay dos ventanas. Si una acción va del 10 al 20
de marzo:
- D, lo de después: del mes de inicio al mes siguiente al fin (marzo y abril: k = 2 meses). El mes de inicio cuenta
  entero aunque la acción empiece a mitad de mes.
- A, lo de antes: los k meses justo antes del mes de inicio (enero y febrero).
Se mide cuando todos los meses de D están cargados y el mes siguiente al fin ya terminó (en hora de Montevideo).

Cómo se mide: se comparan los dos grupos que armó el sorteo y se descuenta lo que cada cliente ya compraba antes
(CUPED). A todos los de la lista, aunque a alguno no le haya llegado la acción (intención de tratar); quien no
compró cuenta como 0. De cada cliente, y (su venta promedio por mes en D) y x (en A), topeadas en el percentil 99.
1. θ = cov(x, y) / var(x), con los dos grupos juntos; y′ = y − θ·(x − x̄).
2. La diferencia: el promedio de y′ de los que recibieron menos el del control.
3. Error estándar de Welch: EE = √(s²R/nR + s²C/nC). Todo sale de Σy, Σy², Σx, Σx² y Σxy de cada grupo.
4. Rango del 95%: la diferencia ± 1,96·EE («Estimación»).
5. El efecto mínimo que se puede ver (80% de potencia, 5% de error): 2,8·EE.
Sin meses de antes cargados no hay ajuste (θ = 0), y se dice.

Las medidas: la venta por cliente por mes (la principal), la frecuencia (días con compra por mes, con el mismo
ajuste), si siguieron comprando (diferencia de proporciones) y el riesgo (el % En riesgo o Perdido en el perfil del
mes siguiente). Y, para el escenario «con acción» de la predicción, lo que rindieron todas juntas
(DerSimonian-Laird: el rango se agranda si rindieron distinto entre sí).

«Grupo chico» (lo que advirtió Valentina: con 75 de control solo se ve un efecto grande) es una regla fija, que depende
solo de cuántos hay de cada lado (`chico_por_regla`: con menos de unos 200 por lado, el mínimo teórico pasa del 20%):
así la previa y el resultado dicen lo mismo. También se avisa si, con los datos, el mínimo pasa del 20%.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

from app.services.clientes_vip_reglas import nombre_mes, sumar_meses

# La versión del método: si cambia, se vuelve a medir todo (va en la huella del resultado). 2 (22/12/2026): el EE de
# las proporciones con la corrección de Agresti y Caffo y «grupo chico» con la regla fija.
VERSION = 2
Z95 = 1.96
Z_MINIMO = 2.8          # 1,96 + 0,84: el efecto que se ve con 80% de potencia y 5% de error
PERCENTIL_TOPE = 0.99
CHICO = 0.20            # efecto mínimo del 20% o más de lo que compra el control: «grupo chico»
MINIMO_POR_LADO = 30    # con menos de un lado, no se da rango: «muy chico para medir»
DISPAREJOS = 2.58       # lo de antes difiere en más de 2,58 EE: «los grupos no arrancaron parejos»
# Con un sorteo mitad y mitad, |recibieron − control| / √n pasa de 3 una vez cada 370: si pasa, los lados quedaron
# desparejos (otra acción antes al mismo grupo con el mismo sorteo, por ejemplo) y se avisa.
LADOS_DESPAREJOS = 3.0
MAX_DIAS = 92           # entre el inicio y el fin de una acción
EFECTO_BUSCADO = 0.05   # «para ver uno de 5% harían falta unos N por grupo»
CANALES = ("mail", "sms", "llamada", "cupon", "otro")
TIPOS = ("riesgo", "frecuencia", "dejaron", "descubrieron", "segmento", "no_calificarian", "alerta")

REGLA = ("Estimación. Se compara a los que recibieron contra su grupo de control (el sorteo de su lista: uno nuevo para "
         "cada acción al mismo grupo), a todos aunque a alguno no le haya llegado, descontando lo que cada uno compraba "
         "antes. Rango del 95%: si cruza el cero, no se puede decir que la acción cambió algo. La principal es la venta; "
         "las otras ayudan a entender.")


def tipo_de_grupo(clave: str) -> str:
    """riesgo, frecuencia, dejaron, descubrieron, alerta o segmento (el del filtro general)."""
    base = clave.split(":", 1)[0]
    return base if base in TIPOS else "segmento"


# ---------------------------------------------------------------------------
# Las ventanas
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Ventanas:
    inicio: date                   # el mes de inicio (día 1)
    fin: date                      # el mes del fin (día 1)
    cierre: date                   # el mes siguiente al fin: cierra la medición
    despues: tuple[date, ...]      # D
    antes: tuple[date, ...]        # A

    @property
    def k(self) -> int:
        return len(self.despues)

    @property
    def mes_antes(self) -> date:
        """El mes justo antes del inicio: el del riesgo de referencia."""
        return sumar_meses(self.inicio, -1)

    @property
    def termina(self) -> date:
        """El primer día después del mes de cierre: desde ese día se puede medir."""
        return sumar_meses(self.cierre, 1)


def ventanas(desde: date, hasta: date) -> Ventanas:
    """Las ventanas de una acción. ValueError si el fin es antes que el inicio o si pasan más de 92 días."""
    if hasta < desde:
        raise ValueError("La fecha de fin es anterior a la de inicio")
    if (hasta - desde).days > MAX_DIAS:
        raise ValueError(f"Una acción dura hasta {MAX_DIAS} días: para más, registrala en partes")
    inicio, fin = desde.replace(day=1), hasta.replace(day=1)
    cierre = sumar_meses(fin, 1)
    k = (cierre.year - inicio.year) * 12 + cierre.month - inicio.month + 1
    return Ventanas(inicio=inicio, fin=fin, cierre=cierre,
                    despues=tuple(sumar_meses(inicio, i) for i in range(k)),
                    antes=tuple(sumar_meses(inicio, i - k) for i in range(k)))


def lo_que_falta(v: Ventanas, cargados, hoy: date) -> tuple[bool, list[date]]:
    """(si el mes de cierre ya terminó, los meses de D que faltan cargar). Se mide con los dos: True y []."""
    return hoy >= v.termina, [m for m in v.despues if m not in cargados]


def se_puede_medir(v: Ventanas, cargados, hoy: date) -> bool:
    termino, faltan = lo_que_falta(v, cargados, hoy)
    return termino and not faltan


# ---------------------------------------------------------------------------
# Las sumas de cada grupo y CUPED con Welch
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Sumas:
    """Lo que trae la consulta de cada grupo: n, Σy, Σy², Σx, Σx² y Σxy."""
    n: int = 0
    sy: float = 0.0
    syy: float = 0.0
    sx: float = 0.0
    sxx: float = 0.0
    sxy: float = 0.0

    def __add__(self, o: "Sumas") -> "Sumas":
        return Sumas(self.n + o.n, self.sy + o.sy, self.syy + o.syy, self.sx + o.sx, self.sxx + o.sxx,
                     self.sxy + o.sxy)


def percentil(valores, p: float = PERCENTIL_TOPE) -> float:
    """Como percentile_cont de Postgres (interpolación lineal). Para las pruebas y la cuenta directa."""
    xs = sorted(valores)
    if not xs:
        return 0.0
    pos = p * (len(xs) - 1)
    i = int(math.floor(pos))
    if i + 1 >= len(xs):
        return float(xs[-1])
    return xs[i] + (xs[i + 1] - xs[i]) * (pos - i)


def sumas_de(pares, tope_y: float | None = None, tope_x: float | None = None) -> Sumas:
    """Las sumas de una lista de (y, x), con los topes si se pasan. Como hace la consulta, para probarla."""
    n = 0
    sy = syy = sx = sxx = sxy = 0.0
    for y, x in pares:
        y = min(y, tope_y) if tope_y is not None else y
        x = min(x, tope_x) if tope_x is not None else x
        n += 1
        sy += y
        syy += y * y
        sx += x
        sxx += x * x
        sxy += x * y
    return Sumas(n, sy, syy, sx, sxx, sxy)


def _var(sq: float, s: float, n: int) -> float:
    return max(0.0, (sq - s * s / n) / (n - 1)) if n > 1 else 0.0


def _cov(sxy: float, sx: float, sy: float, n: int) -> float:
    return (sxy - sx * sy / n) / (n - 1) if n > 1 else 0.0


def theta(r: Sumas, c: Sumas) -> float:
    """θ = cov(x, y) / var(x), con los dos grupos juntos (0 si x no varía)."""
    t = r + c
    vx = _var(t.sxx, t.sx, t.n)
    return _cov(t.sxy, t.sx, t.sy, t.n) / vx if vx > 0 else 0.0


def _ajustada(s: Sumas, th: float) -> float:
    """La varianza de y′ = y − θ·x en un grupo."""
    v = _var(s.syy, s.sy, s.n) + th * th * _var(s.sxx, s.sx, s.n) - 2 * th * _cov(s.sxy, s.sx, s.sy, s.n)
    return max(v, 0.0)


def _r(x: float | None, d: int = 3) -> float | None:
    return None if x is None or not math.isfinite(x) else round(x, d)


def comparar(r: Sumas, c: Sumas, ajustar: bool = True) -> dict:
    """Los que recibieron (r) contra el control (c): los promedios de cada uno (lo de después y lo de antes), la
    diferencia ajustada por lo de antes, su EE de Welch, el rango del 95%, el efecto mínimo que se puede ver, si el
    grupo es chico, si los grupos arrancaron parejos y el veredicto. Sin `ajustar` (no hay meses de antes), θ = 0."""
    if not r.n or not c.n:
        return {"r": None, "c": None, "antes_r": None, "antes_c": None, "diferencia": None, "ee": None,
                "desde": None, "hasta": None, "minimo": None, "minimo_pct": None, "chico": True, "muy_chico": True,
                "theta": 0.0, "ajuste": False, "dispar": False, "veredicto": "muy_chico"}
    th = theta(r, c) if ajustar else 0.0
    yr, yc, xr, xc = r.sy / r.n, c.sy / c.n, r.sx / r.n, c.sx / c.n
    diferencia = (yr - yc) - th * (xr - xc)
    muy_chico = min(r.n, c.n) < MINIMO_POR_LADO
    ee = math.sqrt(_ajustada(r, th) / r.n + _ajustada(c, th) / c.n) if not muy_chico else None
    salida = {"r": _r(yr), "c": _r(yc), "antes_r": _r(xr) if ajustar else None, "antes_c": _r(xc) if ajustar else None,
              "diferencia": _r(diferencia), "ee": _r(ee), "theta": _r(th, 4), "ajuste": bool(ajustar),
              "muy_chico": muy_chico, "desde": None, "hasta": None, "minimo": None, "minimo_pct": None,
              "chico": True, "dispar": False}
    if muy_chico:
        salida["veredicto"] = "muy_chico"
        return salida
    minimo = Z_MINIMO * ee
    salida.update(desde=_r(diferencia - Z95 * ee), hasta=_r(diferencia + Z95 * ee), minimo=_r(minimo),
                  minimo_pct=_r(100 * minimo / yc, 1) if yc > 0 else None)
    salida["chico"] = yc <= 0 or minimo >= CHICO * yc or chico_por_regla(r.n, c.n)
    if ajustar:
        ee_antes = math.sqrt(_var(r.sxx, r.sx, r.n) / r.n + _var(c.sxx, c.sx, c.n) / c.n)
        salida["dispar"] = ee_antes > 0 and abs(xr - xc) > DISPAREJOS * ee_antes
    salida["veredicto"] = veredicto(salida)
    return salida


def veredicto(m: dict) -> str:
    """rindio (el rango queda todo arriba de 0), menos (todo abajo), sin_efecto (cruza el 0) o muy_chico."""
    if m.get("muy_chico") or m.get("desde") is None:
        return "muy_chico"
    if m["desde"] > 0:
        return "rindio"
    if m["hasta"] < 0:
        return "menos"
    return "sin_efecto"


def proporciones(kr: int, nr: int, kc: int, nc: int) -> dict:
    """Una diferencia de proporciones, en puntos (0 a 100): la diferencia, y el EE con p = (k + 1) / (n + 2) de cada
    lado (nunca 0)."""
    if not nr or not nc:
        return {"r": None, "c": None, "diferencia": None, "ee": None, "desde": None, "hasta": None, "minimo": None,
                "muy_chico": True}
    pr, pc = kr / nr, kc / nc
    muy_chico = min(nr, nc) < MINIMO_POR_LADO
    # El EE con la corrección de Agresti y Caffo (un sí y un no más de cada lado): con los dos lados en 0% o en 100%,
    # el de Wald da 0 y el rango salía «entre 0,0 y 0,0 puntos», como si fuera una certeza.
    ar, ac = (kr + 1) / (nr + 2), (kc + 1) / (nc + 2)
    ee = math.sqrt(ar * (1 - ar) / (nr + 2) + ac * (1 - ac) / (nc + 2))
    d = pr - pc
    return {"r": _r(100 * pr, 1), "c": _r(100 * pc, 1), "diferencia": _r(100 * d, 2),
            "ee": None if muy_chico else _r(100 * ee, 2),
            "desde": None if muy_chico else _r(100 * (d - Z95 * ee), 2),
            "hasta": None if muy_chico else _r(100 * (d + Z95 * ee), 2),
            "minimo": None if muy_chico else _r(100 * Z_MINIMO * ee, 2), "muy_chico": muy_chico}


def total(m: dict, recibieron: int, k: int) -> dict | None:
    """Lo que suma la acción en total, estimado: diferencia × recibieron × k meses, con su rango."""
    if m.get("diferencia") is None or m.get("desde") is None:
        return None
    return {"total": round(m["diferencia"] * recibieron * k), "desde": round(m["desde"] * recibieron * k),
            "hasta": round(m["hasta"] * recibieron * k)}


def varianza_residual(r: Sumas, c: Sumas, ajustar: bool = True) -> float:
    """La varianza de y′ por cliente, juntando los dos grupos (para «cuántos harían falta»)."""
    th = theta(r, c) if ajustar else 0.0
    n = r.n + c.n - 2
    if n <= 0:
        return 0.0
    return (_ajustada(r, th) * max(r.n - 1, 0) + _ajustada(c, th) * max(c.n - 1, 0)) / n


def cuantos_por_grupo(varianza: float, efecto: float) -> int | None:
    """Cuántos clientes por grupo hacen falta para ver un efecto (80% de potencia, 5% de error, grupos iguales):
    n = 2·(2,8·σ/δ)²."""
    if efecto <= 0 or varianza <= 0:
        return None
    return math.ceil(2 * Z_MINIMO * Z_MINIMO * varianza / (efecto * efecto))


def minimo_teorico(nr: int, nc: int, cv: float = 1.0, rho: float = 0.7) -> float:
    """El efecto mínimo que se puede ver, como parte de lo que compra el control, con una dispersión de gasto `cv`
    y una correlación `rho` con lo de antes. Con 75 por lado, cerca de 33%; con 1.000, cerca de 9%."""
    return Z_MINIMO * cv * math.sqrt(1 - rho * rho) * math.sqrt(1 / nr + 1 / nc)


def chico_por_regla(nr: int, nc: int) -> bool:
    """La regla fija de Valentina: si con una dispersión y una correlación típicas de los VIP (las de
    `minimo_teorico`) el mínimo que se ve pasa del 20%, el grupo es chico. Pasa con menos de unos 200 por lado (con 75,
    33%). Solo depende de cuántos hay de cada lado: la previa y el resultado dicen lo mismo."""
    return nr > 0 and nc > 0 and minimo_teorico(nr, nc) >= CHICO


def desparejos(nr: int, nc: int) -> bool:
    """Si los que reciben y los de control quedaron más desparejos de lo que da un sorteo mitad y mitad (|z| > 3)."""
    n = nr + nc
    return n > 0 and abs(nr - nc) / math.sqrt(n) > LADOS_DESPAREJOS


# ---------------------------------------------------------------------------
# Lo que rindieron todas juntas (DerSimonian-Laird)
# ---------------------------------------------------------------------------

def combinar(efectos: list[tuple[float, float]]) -> dict | None:
    """Junta lo que rindieron varias acciones [(efecto, EE)], pesando más las de grupos más grandes (1/EE²). Si
    rindieron muy distinto entre sí, el rango se agranda (τ², DerSimonian-Laird). None si no hay ninguna con rango."""
    validos = [(float(e), float(s)) for e, s in efectos
               if e is not None and s is not None and math.isfinite(e) and math.isfinite(s) and s > 0]
    if not validos:
        return None
    w = [1 / (s * s) for _, s in validos]
    sw = sum(w)
    fijo = sum(wi * e for wi, (e, _) in zip(w, validos)) / sw
    q = sum(wi * (e - fijo) ** 2 for wi, (e, _) in zip(w, validos))
    gl = len(validos) - 1
    c = sw - sum(wi * wi for wi in w) / sw
    tau2 = max(0.0, (q - gl) / c) if gl > 0 and c > 0 else 0.0
    ws = [1 / (s * s + tau2) for _, s in validos]
    efecto = sum(wi * e for wi, (e, _) in zip(ws, validos)) / sum(ws)
    ee = math.sqrt(1 / sum(ws))
    return {"efecto": _r(efecto), "ee": _r(ee), "desde": _r(efecto - Z95 * ee), "hasta": _r(efecto + Z95 * ee),
            "acciones": len(validos), "tau2": _r(tau2), "distintas": tau2 > 0}


# ---------------------------------------------------------------------------
# Los textos (en castellano: para Valentina y el registro; la pantalla arma los suyos con las claves es, en y pt)
# ---------------------------------------------------------------------------

def plata(n: float | None) -> str:
    if n is None:
        return "—"
    return "$ " + f"{round(n):,}".replace(",", ".")


def _pct(x: float | None) -> str:
    return "—" if x is None else f"{x:.0f}%"


def texto_del_veredicto(venta: dict) -> str:
    """La frase del resultado de la venta."""
    v = venta.get("veredicto")
    if v == "rindio":
        return (f"Rindió: los que recibieron compraron {plata(venta['diferencia'])} más por cliente por mes (entre "
                f"{plata(venta['desde'])} y {plata(venta['hasta'])}).")
    if v == "menos":
        return (f"Los que recibieron compraron menos que el control: {plata(-venta['diferencia'])} menos por cliente "
                f"por mes (entre {plata(-venta['hasta'])} y {plata(-venta['desde'])}).")
    if v == "sin_efecto":
        pct = "" if venta.get("minimo_pct") is None else f" (±{_pct(venta['minimo_pct'])} de lo que compran)"
        return f"No se ve un efecto. Con estos grupos solo se vería uno de ±{plata(venta['minimo'])}{pct} o más."
    return (f"Muy chico para medir: hace falta al menos {MINIMO_POR_LADO} clientes de cada lado. Los que recibieron "
            f"compraron {plata(venta.get('r'))} por cliente por mes; el control, {plata(venta.get('c'))}.")


def texto_de_espera(v: Ventanas, faltan: list[date], termino: bool) -> str:
    """«Esperando abril 2027», o lo que falte cargar."""
    if not termino:
        return f"Esperando {nombre_mes(v.cierre)}: se mide sola cuando termine y se cargue."
    return "Falta cargar " + ", ".join(nombre_mes(m) for m in faltan) + "."


def aviso_de_grupo_chico(previa: dict) -> str | None:
    """El aviso de Valentina antes de registrar: con un control chico solo se ve un efecto grande."""
    venta = previa.get("venta") or {}
    if venta.get("muy_chico"):
        return (f"Con {previa.get('control')} de control y {previa.get('recibirian')} que reciben no se puede medir: "
                f"hace falta al menos {MINIMO_POR_LADO} de cada lado.")
    if not venta.get("chico"):
        return None
    pct = venta.get("minimo_pct")
    falta = previa.get("para_5")
    extra = ""
    if falta:
        extra = f"; para ver uno de {round(100 * EFECTO_BUSCADO)}% harían falta unos {_miles(falta)} por grupo"
    return f"Con {_miles(previa.get('control'))} de control solo se va a ver un efecto de ±{_pct(pct)} o más{extra}."


def _miles(n) -> str:
    return "—" if n is None else f"{int(n):,}".replace(",", ".")
