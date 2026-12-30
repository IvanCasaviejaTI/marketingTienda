"""Clientes VIP: las alertas de cada cliente contra su propia historia (30/12/2026). Lo puro: sin base, sin numpy.

Ivan (30/12/2026): «hay que basarse en el comportamiento de cada uno de esos clientes». Hasta acá cada cliente tenía tres
medidas de riesgo distintas (un estado, un puntaje de 0 a 100 y una probabilidad de Valentina) y la pantalla decía «Alto
riesgo» sin decir de qué ni por qué. Ahora hay cuatro alertas, cada una con su motivo:

- pausa: no compra hace más meses que en cualquiera de sus pausas de antes;
- mes: en el último mes cerrado compró menos de la mitad que en el mismo mes del año anterior (y que su promedio), y ese
  mes del año anterior había comprado por lo menos su promedio;
- dias: sigue viniendo, pero la mitad de los días por mes o menos que siempre;
- categoria: una categoría que compraba casi todos los meses cayó a la mitad o menos en los últimos 3 meses.

Nada de esto dice que deje de ser VIP: VIP son los 10.000 que más gastaron en el último año (Ivan, 30/12/2026).

Con los datos por mes no se sabe el día de cada compra: el ritmo se mide en meses con y sin compras y en días con compra
por mes. Lo calcula para todos el trabajo aparte (app/services/vip_etapa6/alertas.py, con numpy) después de cada carga; acá
están los números de las reglas, los nombres y las frases que se leen. Si cambia una regla, cambia acá.
"""
from __future__ import annotations

from app.services.clientes_vip_reglas import MESES_ES

# Sube cuando cambia una regla: lo guardado con otra versión se vuelve a calcular solo.
VERSION = 1

MESES_ANTES = 12            # hace falta un año de meses cargados antes del que se mira (más ese)
MESES_DE_NUEVO = 3          # con menos de 3 meses desde su primera compra no hay con qué comparar: «Nuevo»
CAIDA = 0.50                # «mucho menos»: la mitad o menos
MENOS_DIAS = 2.0            # además, por lo menos 2 días menos por mes (si no, 1 día en vez de 2 sería una alerta)
MESES_CORTOS = 3            # los días y las categorías se miran en el promedio de los últimos 3 meses
HABITUAL = 0.75             # una categoría habitual: la compró en 3 de cada 4 meses
PESO_CATEGORIA = 0.10       # …y pesa 10% o más de lo que gasta por mes
CATEGORIA_VINO = 0.20       # si toda la categoría vende menos del 20% de lo normal en un mes, ese archivo no la trajo
SUBCATEGORIA_HABITUAL = 0.60
SUBCATEGORIAS_POR_CLIENTE = 8

# Las alertas, de la que manda a la que menos: la primera que tiene un cliente es la principal.
TIPOS = ("pausa", "mes", "dias", "categoria")
BIT = {t: 1 << i for i, t in enumerate(TIPOS)}
NOMBRES = {
    "pausa": "Pausa rara para ese cliente",
    "mes": "Mucho menos que el mismo mes del año anterior",
    "dias": "Viene menos días",
    "categoria": "Se le cayó una categoría",
}
REGLAS = {
    "pausa": ("Lleva más meses seguidos sin comprar que en cualquiera de sus pausas de antes. Si ya hizo pausas así de "
              "largas, no salta: se cuenta aparte."),
    "mes": ("En el último mes cerrado compró menos de la mitad que en el mismo mes del año anterior y menos de la mitad de "
            "su promedio de 12 meses. Cuenta solo si ese mes del año anterior había comprado por lo menos su promedio."),
    "dias": ("Sigue comprando, pero en los últimos 3 meses vino la mitad de los días por mes o menos que en el año "
             "anterior a esos meses, y por lo menos 2 días menos."),
    "categoria": ("Una categoría que compraba en 3 de cada 4 meses, y que era el 10% o más de lo que gasta, cayó a la mitad o "
                  "menos en el promedio de los últimos 3 meses, contra el año de antes y contra los mismos 3 meses del año "
                  "anterior. Una categoría que no vino en el archivo no cuenta."),
}
QUE_ES_LA_PLATA = ("Estimación: lo que compraba por mes y hoy no compra (su promedio de 12 meses menos lo que compra ahora; en una "
                   "categoría, lo mismo de esa categoría). Si tiene más de una alerta, cuenta una sola vez, la más grande.")
NO_ES_DEJAR_DE_SER_VIP = ("Estar en alerta no saca a nadie de VIP: VIP son los que más gastaron en el último año.")

# Qué hacer con cada una (una sugerencia en la pantalla: no se le manda nada a nadie).
QUE_HACER = {
    "pausa": "Llamarlo o escribirle y preguntarle qué pasó, con un beneficio para volver en lo que más compraba{categoria}.",
    "mes": "Un cupón para este mes en lo que más compraba{categoria}.",
    "dias": "Un beneficio por volver en la semana: descuento en la próxima compra o envío sin cargo.",
    "categoria": "Un cupón de {nombre}, que es lo que dejó de llevar.",
}

# El estado de cada cliente: uno solo.
ESTADOS = ("alerta", "su_pausa", "nuevo", "crece", "estable", "baja", "sin_compras")
ESTADO = {e: i for i, e in enumerate(ESTADOS)}
NOMBRES_ESTADO = {
    "alerta": "En alerta", "su_pausa": "En una pausa de las suyas", "nuevo": "Nuevo", "crece": "Compra más que siempre",
    "estable": "Compra como siempre", "baja": "Compra un poco menos", "sin_compras": "Sin compras en el último año",
}
SUBE, BAJA = 1.10, 0.90     # contra su promedio, en los últimos 3 meses

GRUPO = "alerta:"           # la clave de un grupo para accionar: «alerta:pausa»…, «alerta:todas»
TODAS = "todas"


def mes_de_abs(a: int) -> str:
    """2026 * 12 + 10 → «2026-11». Pura."""
    return f"{a // 12:04d}-{a % 12 + 1:02d}"


def nombre_del_mes(a: int) -> str:
    return f"{MESES_ES[a % 12]} {a // 12}"


def tipos_de(bits: int) -> list[str]:
    """Los tipos de alerta de un cliente, el principal primero. Pura."""
    return [t for t in TIPOS if bits & BIT[t]]


def pesos(x: float) -> str:
    return "$ " + f"{round(x):,}".replace(",", ".")


def _meses(n: int) -> str:
    return "un mes" if n == 1 else f"{n} meses"


def _dias(decimos: int) -> str:
    x = decimos / 10
    return (f"{x:.0f}" if abs(x - round(x)) < 0.05 else f"{x:.1f}").replace(".", ",")


def frase(tipo: str, f: dict) -> str:
    """El motivo en una frase, con sus números. `f`: lo que guarda el trabajo de ese cliente (ver alertas.py). Pura."""
    if tipo == "pausa":
        antes = ("hasta ahora compraba todos los meses" if f["pausa_antes"] == 0
                 else f"su pausa más larga había sido de {_meses(f['pausa_antes'])}")
        return f"No compra hace {_meses(f['pausa'])} y {antes}. Gastaba {pesos(f['promedio'])} por mes."
    if tipo == "mes":
        mes, anterior = nombre_del_mes(f["mes"]), nombre_del_mes(f["mes"] - 12)
        ahora = "no compró nada" if f["ahora"] <= 0 else f"compró {pesos(f['ahora'])}"
        return f"En {mes} {ahora} y en {anterior} había comprado {pesos(f['anio_antes'])}."
    if tipo == "dias":
        return f"Viene {_dias(f['dias_ahora'])} días por mes y venía {_dias(f['dias_antes'])}."
    if tipo == "categoria":
        ahora = "ya no compra nada" if f["cat_ahora"] <= 0 else f"compra {pesos(f['cat_ahora'])}"
        return f"De {f['categoria']} compraba {pesos(f['cat_antes'])} por mes y ahora {ahora}."
    raise ValueError(f"No existe la alerta {tipo!r}")


def que_hacer(tipo: str, f: dict, principal: str | None = None) -> str:
    """La sugerencia, con la categoría que corresponde (`principal`: la que más compra). Pura."""
    if tipo == "categoria":
        return QUE_HACER[tipo].format(nombre=f["categoria"])
    return QUE_HACER[tipo].format(categoria=f" ({principal})" if principal else "")


def tipo_de_la_clave(clave: str) -> str | None:
    """«alerta:pausa» → «pausa»; «alerta:todas» → «todas»; None si no es una de estas. Pura."""
    if not clave.startswith(GRUPO):
        return None
    t = clave[len(GRUPO):]
    return t if t in TIPOS or t == TODAS else None


def nombre_del_grupo(tipo: str) -> str:
    return "En alerta" if tipo == TODAS else NOMBRES[tipo]


# ---------------------------------------------------------------------------
# Las promociones: qué parte de la compra eran productos de una acción (30/12/2026)
# ---------------------------------------------------------------------------

NO_ES_CAUSA = ("Dice que compró productos que estaban en la acción, no que haya comprado por la acción: muchos ya los compraba "
               "antes.")
FALTAN_LOS_TICKETS = ("Aparece cuando lleguen los tickets con el SKU de cada producto: hoy la plataforma guarda de cada "
                      "cliente el mes y la categoría, no el producto.")


def parte_en_acciones(compras, acciones: dict[int, set[str]]) -> dict:
    """De lo que compró un cliente, cuánto eran productos de cada acción. `compras`: (sku, venta) de cada línea;
    `acciones`: acción → sus SKU (ya normalizados). Un producto puede estar en dos acciones: cuenta en cada una, y una
    sola vez en `en_alguna`. Pura (lista para cuando los tickets traigan el SKU)."""
    total = en_alguna = 0.0
    por_accion = dict.fromkeys(acciones, 0.0)
    for sku, venta in compras:
        v = float(venta or 0)
        total += v
        esta = False
        for a, skus in acciones.items():
            if sku in skus:
                por_accion[a] += v
                esta = True
        en_alguna += v if esta else 0

    def pct(x: float) -> float | None:
        return round(100 * x / total, 1) if total > 0 else None
    return {"total": round(total), "en_alguna": round(en_alguna), "pct": pct(en_alguna),
            "acciones": [{"accion": a, "venta": round(v), "pct": pct(v)}
                         for a, v in sorted(por_accion.items(), key=lambda x: (-x[1], x[0])) if v > 0]}
