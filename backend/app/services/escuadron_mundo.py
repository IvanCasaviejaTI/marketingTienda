"""El mundo de la oficina del Escuadrón: cada uno decide solo qué hace (15/12/2026).

Ivan: «quiero que ellos dispongan su movimiento… que tengan su propio
movimiento de NPC dentro de esa oficina», y que cumplan el horario.

- Cada integrante tiene necesidades que suben y bajan con el tiempo
  (cansancio, hambre, ganas de charlar y aburrimiento) y su manera de ser (a
  qué le tira: Bruno al café, Sofía a la biblioteca, Ramiro a la siesta…).
- Cuando termina lo que estaba haciendo, elige lo siguiente: lo que más
  alivia lo que necesita, con su manera de ser y una pizca de azar. El azar
  sale de la hora y de quién es, no de un dado: con lo mismo, lo mismo.
- El horario manda y no lo decide el azar: si trabaja de verdad (lo que avisó
  o el marcador de la noche), está en su escritorio o buscando; de 13 a 14
  almuerza; y duerme según su turno de verdad (Ivan, 15/12/2026: «se supone
  que ellos trabajan en la madrugada»): los siete del turno de noche
  trabajan de 2 a 6, de lunes a viernes, y duermen antes y después (de 23 a
  1:45 y de 6 a 8; las noches sin turno, de 23 a 8). Valentina, que es de
  día, duerme de 23 a 7. Nunca duermen en su turno.
- Lo que pasa de verdad los mueve: cuando alguien deja una entrega, uno o dos
  se acercan a su escritorio a verla; cuando sale un cartel, los técnicos
  (Tomás, Bruno y Ramiro) van a ver qué pasó.
- El mundo vive en el servidor (Render corre un solo proceso): todos ven la
  misma oficina. Avanza de a un minuto cuando alguien mira, sin tokens y con
  muy poca memoria (son ocho).
- El navegador solo dibuja: recibe de cada uno dónde está, qué hace, desde
  cuándo y lo que viene en los próximos minutos, y anima el camino
  (frontend/lib/escuadron/mundo.ts, con los mismos nombres de los rincones).
"""
from __future__ import annotations

import copy
import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.services.calendario_consultas import URUGUAY

# ---------------------------------------------------------------------------
# El horario
# ---------------------------------------------------------------------------

ALMUERZO = 13            # de 13 a 14, como en Tienda
DUERMEN_DESDE = 23       # todos se van a dormir a las 23
DUERMEN_HASTA = 7        # Valentina (es de día) se levanta a las 7
# El turno de noche (la rutina de la noche, de 2 a 6 de lunes a viernes): los
# siete se levantan a las 1:45, y al terminar duermen hasta las 8.
TURNO_NOCHE = ("sofia", "martina", "lucia", "tomas", "bruno", "ramiro", "clara")
TURNO_DESDE_MIN = 1 * 60 + 45
TURNO_HASTA_MIN = 6 * 60
LEVANTAN_NOCHE = 8
ADELANTE_MIN = 3         # lo que se manda de lo que viene, para que el navegador lo anime a tiempo
ATRAS_MIN = 3            # y lo de recién (para el camino de quien acaba de salir)
ARRANQUE_MIN = 150       # al prender, el mundo arranca un rato antes de ahora (así ya tiene historia)
MAX_PONERSE_AL_DIA_MIN = 26 * 60

NECESIDADES = ("cansancio", "hambre", "charla", "aburrimiento")

# ---------------------------------------------------------------------------
# Los rincones (los mismos nombres que frontend/lib/escuadron/mundo.ts)
# ---------------------------------------------------------------------------

# Dónde descansa cada uno (y almuerza) y dónde duerme.
CASA = {
    "sofia": "puf_azul", "martina": "sillon_izq", "lucia": "almohadon", "tomas": "cartas_1",
    "bruno": "cartas_2", "ramiro": "puf_naranja", "clara": "cafetera", "valentina": "sillon_der",
}
CAMA = {**CASA, "clara": "sillon_medio"}
# Qué hace en su rincón cuando descansa.
EN_CASA = {
    "sofia": "leyendo", "martina": "celular", "lucia": "leyendo", "tomas": "jugando",
    "bruno": "jugando", "ramiro": "durmiendo", "clara": "cafe", "valentina": "leyendo",
}
# Cómo se dice en la lista lo que hace en su rincón.
EN_CASA_TEXTO = {
    "sofia": "Leyendo en el puf", "martina": "Con el celular en el sillón", "lucia": "Leyendo en el almohadón",
    "tomas": "Armando un solitario", "bruno": "Armando un solitario", "ramiro": "Echándose una siesta en el puf",
    "clara": "Con un café junto a la cafetera", "valentina": "Leyendo en el sillón",
}
# Para ver una entrega o un cartel: parados frente al escritorio de quien la dejó.
VISITA = ("visita_{}_1", "visita_{}_2")
TECNICOS = ("tomas", "bruno", "ramiro")
# Para charlar de a dos: los dos lugares de cada par (el rincón de alguien, solo si ese alguien
# es de los dos: el de cada uno nunca lo ocupa otro, así al volver no se pisan).
PARES_PARA_CHARLAR = (("cafetera", "cafetera_2"), ("charla_1", "charla_2"), ("charla_3", "charla_4"),
                      ("sillon_izq", "sillon_medio"), ("sillon_medio", "sillon_der"))
CARTAS = ("cartas_1", "cartas_2")


@dataclass(frozen=True)
class Accion:
    clave: str
    lugares: tuple[str, ...]     # dónde se hace («casa» y «cama»: el suyo)
    actividad: str               # cómo se dibuja («casa»: lo que hace en su rincón)
    dura: tuple[int, int]        # minutos, como poco y como mucho
    alivia: dict[str, float]     # cuánto baja cada necesidad por minuto
    texto: str                   # para la lista («Tomando un café»)
    de_a_dos: bool = False
    base: float = 0.0            # lo que vale aunque no alivie mucho (quedarse tranquilo en su rincón)


ACCIONES: dict[str, Accion] = {a.clave: a for a in (
    Accion("descansar", ("casa",), "casa", (4, 11), {"cansancio": 0.5}, "Descansando en su rincón", base=30),
    Accion("siesta", ("cama",), "durmiendo", (15, 35), {"cansancio": 1.4}, "Durmiendo una siesta"),
    Accion("cafe", ("cafetera", "cafetera_2"), "cafe", (3, 8), {"hambre": 2.5, "cansancio": 1.2},
           "Tomando un café"),
    Accion("biblioteca", ("biblioteca_1", "biblioteca_2"), "libro", (3, 7), {"aburrimiento": 3.5},
           "Buscando un libro en el archivo"),
    Accion("pizarron", ("pizarron_1", "pizarron_2"), "pizarron", (3, 7), {"aburrimiento": 3.0},
           "Anotando ideas en el pizarrón"),
    Accion("ventana", ("ventana_1", "ventana_2"), "mirando", (2, 5), {"aburrimiento": 2.0, "cansancio": 0.6},
           "Mirando por la ventana"),
    Accion("cartas", CARTAS, "jugando", (10, 22), {"charla": 2.5, "aburrimiento": 2.5}, "Jugando a las cartas",
           de_a_dos=True),
    Accion("charlar", (), "charlando", (4, 10), {"charla": 4.0, "aburrimiento": 1.0}, "Charlando", de_a_dos=True),
)}

# Lo que no se elige: lo manda el horario o lo que pasa de verdad.
OBLIGADAS = {
    "trabajar": Accion("trabajar", ("trabajo",), "trabajo", (1, 1), {"aburrimiento": 2.0}, ""),
    "almorzar": Accion("almorzar", ("casa",), "comiendo", (60, 60), {"hambre": 6.0, "charla": 1.0}, "Almorzando"),
    "dormir": Accion("dormir", ("cama",), "durmiendo", (60, 60), {"cansancio": 1.5}, "Durmiendo"),
    "visitar": Accion("visitar", (), "visita", (3, 5), {"aburrimiento": 2.0, "charla": 1.0}, ""),
}

# Cuánto sube cada necesidad por minuto, con la manera de ser de cada uno.
SUBE = {"cansancio": 0.10, "hambre": 0.11, "charla": 0.13, "aburrimiento": 0.16}
RITMO = {  # cansancio, charla, aburrimiento (1 = como todos)
    "sofia": (1.0, 0.9, 1.3), "martina": (1.0, 1.4, 1.1), "lucia": (0.9, 1.0, 1.2), "tomas": (1.0, 1.0, 1.0),
    "bruno": (1.1, 1.1, 1.0), "ramiro": (1.6, 0.9, 0.7), "clara": (1.0, 1.4, 1.0), "valentina": (1.0, 0.7, 1.1),
}
# A qué le tira cada uno (1 = como todos).
GUSTOS: dict[str, dict[str, float]] = {
    "sofia": {"biblioteca": 1.7, "pizarron": 1.2, "ventana": 0.8, "cafe": 0.8, "cartas": 0.6, "siesta": 0.6},
    "martina": {"ventana": 1.5, "charlar": 1.4, "biblioteca": 0.7, "pizarron": 0.7},
    "lucia": {"pizarron": 1.7, "ventana": 1.3, "cartas": 0.7},
    "tomas": {"cartas": 1.7, "pizarron": 1.3, "siesta": 0.6},
    "bruno": {"cafe": 1.9, "cartas": 1.5, "biblioteca": 0.7},
    "ramiro": {"siesta": 1.9, "ventana": 0.6, "pizarron": 0.6, "biblioteca": 0.6},
    "clara": {"charlar": 1.6, "cafe": 1.2, "pizarron": 1.2, "siesta": 0.6},
    "valentina": {"biblioteca": 1.5, "ventana": 1.1, "charlar": 0.7, "cartas": 0.7},
}


# ---------------------------------------------------------------------------
# El azar (siempre el mismo para lo mismo)
# ---------------------------------------------------------------------------

def azar(*partes: Any) -> float:
    """Un número entre 0 y 1 que sale de las partes: con lo mismo, lo mismo. Pura."""
    h = hashlib.blake2b("|".join(str(p) for p in partes).encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(h, "big") / 2 ** 64


def segundos_de(clave: str) -> int:
    """Cada uno se mueve a su segundo del minuto, así no salen todos juntos. Pura."""
    return int(azar("segundo", clave) * 50)


# ---------------------------------------------------------------------------
# El estado de cada uno
# ---------------------------------------------------------------------------

@dataclass
class Paso:
    """Lo que hace desde un momento: dónde, cómo y con quién."""
    desde: datetime
    rincon: str
    actividad: str
    accion: str
    con: str = ""
    que: str = ""


@dataclass
class Personaje:
    clave: str
    necesidades: dict[str, float]
    paso: Paso
    hasta: datetime                    # cuándo termina lo que está haciendo (y elige otra cosa)
    antes: Paso | None = None          # lo de antes (de dónde viene)


@dataclass
class Mundo:
    minuto: datetime
    gente: dict[str, Personaje]
    vistos: set[str] = field(default_factory=set)   # las entregas y los carteles que ya fueron a ver


@dataclass(frozen=True)
class Real:
    """Lo que pasa de verdad, de cada uno: si trabaja (o busca) y su entrega y su cartel."""
    estado: str = "descansando"
    entrega_en: datetime | None = None
    alerta_en: datetime | None = None


def _local(momento: datetime) -> datetime:
    return momento.astimezone(URUGUAY)


def hay_turno_de_noche(momento: datetime) -> bool:
    """Si esa madrugada trabaja el turno de noche (la rutina corre de lunes a viernes a las 2). Pura."""
    return _local(momento).weekday() < 5


def es_de_dormir(clave: str, momento: datetime) -> bool:
    """Si a esa hora le toca dormir, según su turno de verdad. Pura."""
    local = _local(momento)
    minutos = local.hour * 60 + local.minute
    if local.hour >= DUERMEN_DESDE:
        return True
    if clave not in TURNO_NOCHE:
        return local.hour < DUERMEN_HASTA
    if not hay_turno_de_noche(momento):
        return local.hour < LEVANTAN_NOCHE
    # Noche de turno: duermen hasta que se levantan para el turno y, al terminar, hasta las 8.
    return minutos < TURNO_DESDE_MIN or TURNO_HASTA_MIN <= minutos < LEVANTAN_NOCHE * 60


def es_de_almorzar(momento: datetime) -> bool:
    return _local(momento).hour == ALMUERZO


def obligada(clave: str, real: Real | None, minuto: datetime) -> str | None:
    """Lo que manda el horario (o lo que pasa de verdad), o None si es libre. Pura."""
    if real is not None and real.estado in ("trabajando", "buscando"):
        return "trabajar"
    if es_de_almorzar(minuto):
        return "almorzar"
    if es_de_dormir(clave, minuto):
        return "dormir"
    return None


def lugar_de(clave: str, lugar: str) -> str:
    return CASA[clave] if lugar == "casa" else CAMA[clave] if lugar == "cama" else lugar


def texto_de(clave: str, accion: Accion) -> str:
    """Lo que dice la lista: en su rincón, lo de cada uno; si no, lo de la acción."""
    return EN_CASA_TEXTO.get(clave, accion.texto) if accion.clave == "descansar" else accion.texto


def actividad_de(clave: str, accion: Accion, rincon: str) -> str:
    if accion.actividad == "casa":
        return EN_CASA[clave]
    if accion.clave == "almorzar" and clave == "clara":
        return "mate"
    if accion.clave == "trabajar":
        return "trabajo"
    return accion.actividad


# ---------------------------------------------------------------------------
# El arranque
# ---------------------------------------------------------------------------

def _necesidades_al_arrancar(clave: str, momento: datetime) -> dict[str, float]:
    """Cómo está cada uno al prender el mundo, según la hora (más cansado a la noche, con hambre
    antes de comer) y un poco de cada uno. Pura."""
    local = _local(momento)
    horas_despierto = (local.hour - DUERMEN_HASTA) % 24 + local.minute / 60
    desde_que_comio = (local.hour - ALMUERZO - 1) % 24 if local.hour >= ALMUERZO + 1 else (local.hour + 4) % 24
    return {
        "cansancio": min(90.0, 10 + horas_despierto * 4 + azar("c", clave, local.date()) * 15),
        "hambre": min(90.0, 10 + desde_que_comio * 6 + azar("h", clave, local.date()) * 10),
        "charla": 20 + azar("s", clave, local.date()) * 40,
        "aburrimiento": 20 + azar("a", clave, local.date()) * 40,
    }


def arrancar(momento: datetime, claves: tuple[str, ...]) -> Mundo:
    """El mundo al prender: cada uno en su rincón, descansando. Pura."""
    minuto = momento.replace(second=0, microsecond=0)
    gente = {}
    for clave in claves:
        accion = ACCIONES["descansar"]
        rincon = lugar_de(clave, "casa")
        paso = Paso(minuto, rincon, actividad_de(clave, accion, rincon), "descansar", que=texto_de(clave, accion))
        gente[clave] = Personaje(clave, _necesidades_al_arrancar(clave, minuto), paso,
                                 minuto + timedelta(minutes=1 + int(azar("fin", clave, minuto) * 8)))
    return Mundo(minuto, gente)


# ---------------------------------------------------------------------------
# Un minuto
# ---------------------------------------------------------------------------

def _accion(clave: str) -> Accion:
    return ACCIONES.get(clave) or OBLIGADAS[clave]


def _sube(p: Personaje, minuto: datetime) -> None:
    """Las necesidades de un minuto: suben solas y baja lo que alivia lo que está haciendo."""
    cansancio, charla, aburrimiento = RITMO.get(p.clave, (1.0, 1.0, 1.0))
    accion = _accion(p.paso.accion)
    de_noche = es_de_dormir(p.clave, minuto)
    sube = {
        "cansancio": SUBE["cansancio"] * cansancio * (1.5 if p.paso.accion == "trabajar" else 1.0),
        "hambre": SUBE["hambre"] * (0.3 if de_noche else 1.0),
        "charla": SUBE["charla"] * charla * (0.2 if de_noche else 1.0),
        "aburrimiento": SUBE["aburrimiento"] * aburrimiento * (0.2 if de_noche else 1.0),
    }
    if p.paso.con:
        sube["charla"] -= 2.0
    for n in NECESIDADES:
        valor = p.necesidades[n] + sube[n] - accion.alivia.get(n, 0.0)
        p.necesidades[n] = max(0.0, min(100.0, valor))


def _ocupados(mundo: Mundo, *sin: str) -> set[str]:
    """Los rincones ocupados (salvo los de `sin`) y los de cada uno de los demás (aunque no esté)."""
    return ({p.paso.rincon for c, p in mundo.gente.items() if c not in sin}
            | {CASA[c] for c in mundo.gente if c not in sin and c in CASA})


def _cambiar(mundo: Mundo, p: Personaje, accion: Accion, rincon: str, minuto: datetime, dura: int,
             con: str = "", que: str = "", actividad: str | None = None) -> None:
    momento = minuto + timedelta(seconds=segundos_de(p.clave))
    nuevo = Paso(momento, rincon, actividad or actividad_de(p.clave, accion, rincon), accion.clave, con,
                 que or texto_de(p.clave, accion))
    if (nuevo.rincon, nuevo.actividad, nuevo.accion, nuevo.con) != (p.paso.rincon, p.paso.actividad,
                                                                     p.paso.accion, p.paso.con):
        p.antes, p.paso = p.paso, nuevo
    p.hasta = minuto + timedelta(minutes=max(1, dura))


def _dura(accion: Accion, *partes: Any) -> int:
    lo, hi = accion.dura
    return lo + int(azar("dura", accion.clave, *partes) * (hi - lo + 1))


def _libre(p: Personaje, minuto: datetime) -> bool:
    """Si se le puede proponer algo: está descansando en su rincón o ya terminó lo suyo."""
    return p.paso.accion not in ("trabajar", "almorzar", "dormir", "visitar") and (
        p.paso.accion == "descansar" or minuto >= p.hasta) and not p.paso.con


def _puntaje(p: Personaje, accion: Accion, minuto: datetime) -> float:
    gusto = GUSTOS.get(p.clave, {}).get(accion.clave, 1.0)
    alivio = sum(p.necesidades[n] * peso for n, peso in accion.alivia.items())
    repite = 0.55 if p.paso.accion == accion.clave or (p.antes and p.antes.accion == accion.clave) else 1.0
    return (accion.base + alivio) * gusto * repite + azar("elige", p.clave, accion.clave, minuto) * 25


def _companero(mundo: Mundo, p: Personaje, minuto: datetime) -> Personaje | None:
    """Con quién: el libre al que más ganas de charlar le quedan (y un poco de azar). Pura."""
    candidatos = [o for c, o in mundo.gente.items() if c != p.clave and _libre(o, minuto)
                  and obligada(c, None, minuto) is None]
    if not candidatos:
        return None
    return max(candidatos, key=lambda o: o.necesidades["charla"] + azar("con", p.clave, o.clave, minuto) * 30)


def _elegir(mundo: Mundo, p: Personaje, minuto: datetime) -> None:
    """Lo que hace cuando termina lo suyo: lo que más le rinde, si hay lugar."""
    ocupados = _ocupados(mundo, p.clave)
    opciones = sorted(ACCIONES.values(), key=lambda a: -_puntaje(p, a, minuto))
    for accion in opciones:
        if accion.de_a_dos:
            otro = _companero(mundo, p, minuto)
            if otro is None:
                continue
            de_los_dos = _ocupados(mundo, p.clave, otro.clave)
            pares = [CARTAS] if accion.clave == "cartas" else list(PARES_PARA_CHARLAR)
            libres = [par for par in pares if not set(par) & de_los_dos]
            if not libres:
                continue
            lugares = libres[int(azar("par", p.clave, minuto) * len(libres))]
            suyos = (CASA.get(p.clave), CASA.get(otro.clave))
            if lugares[1] == suyos[0] or lugares[0] == suyos[1]:
                lugares = (lugares[1], lugares[0])  # si el par tiene el rincón de uno, ese va al suyo
            elif not set(suyos) & set(lugares) and (lugares[0] == otro.paso.rincon or lugares[1] == p.paso.rincon):
                lugares = (lugares[1], lugares[0])  # si no, cada uno al lado que le queda más cerca
            dura = _dura(accion, p.clave, minuto)
            actividad = "cafe" if lugares == PARES_PARA_CHARLAR[0] else None
            _cambiar(mundo, p, accion, lugares[0], minuto, dura, con=otro.clave,
                     que=f"{accion.texto} con {otro.clave}", actividad=actividad)
            _cambiar(mundo, otro, accion, lugares[1], minuto, dura, con=p.clave,
                     que=f"{accion.texto} con {p.clave}", actividad=actividad)
            return
        lugares = [lugar_de(p.clave, x) for x in accion.lugares]
        libres = [x for x in lugares if x not in ocupados]
        if not libres:
            continue
        rincon = libres[int(azar("donde", p.clave, accion.clave, minuto) * len(libres))]
        _cambiar(mundo, p, accion, rincon, minuto, _dura(accion, p.clave, minuto))
        return
    _cambiar(mundo, p, ACCIONES["descansar"], lugar_de(p.clave, "casa"), minuto, 5)


def _a_ver(mundo: Mundo, reales: dict[str, Real], minuto: datetime) -> None:
    """Lo que pasa de verdad: una entrega nueva o un cartel nuevo traen visitas a ese escritorio."""
    for clave, real in reales.items():
        for tipo, en, quienes in (("entrega", real.entrega_en, None), ("alerta", real.alerta_en, TECNICOS)):
            if en is None:
                continue
            marca = f"{tipo}:{clave}:{en.isoformat()}"
            demora = 1 + int(azar("demora", marca) * 4)
            if marca in mundo.vistos or not (en + timedelta(minutes=demora) <= minuto <= en + timedelta(minutes=45)):
                continue
            libres = [o for c, o in mundo.gente.items() if c != clave and _libre(o, minuto)
                      and (quienes is None or c in quienes)]
            if not libres:
                continue
            mundo.vistos.add(marca)
            libres.sort(key=lambda o: azar("visita", marca, o.clave))
            cuantos = 1 + int(azar("cuantos", marca) * 2)
            for i, o in enumerate(libres[:cuantos]):
                que = (f"Mirando lo que dejó {clave}" if tipo == "entrega" else f"Viendo qué le pasó a {clave}")
                _cambiar(mundo, o, OBLIGADAS["visitar"], VISITA[i].format(clave), minuto,
                         _dura(OBLIGADAS["visitar"], marca, o.clave), que=que, actividad="visita")


def un_minuto(mundo: Mundo, reales: dict[str, Real]) -> None:
    """Avanza el mundo un minuto. Pura salvo por el mundo que recibe."""
    minuto = mundo.minuto + timedelta(minutes=1)
    mundo.minuto = minuto
    for p in mundo.gente.values():
        _sube(p, minuto)
    # Primero lo que manda el horario.
    for clave, p in mundo.gente.items():
        manda = obligada(clave, reales.get(clave), minuto)
        if manda is None:
            if p.paso.accion in OBLIGADAS and p.paso.accion != "visitar":
                # Terminó lo obligado (se despertó, terminó de almorzar o de trabajar): descansa un rato.
                _cambiar(mundo, p, ACCIONES["descansar"], lugar_de(clave, "casa"), minuto,
                         2 + int(azar("vuelve", clave, minuto) * 4))
            continue
        accion = OBLIGADAS[manda]
        rincon = lugar_de(clave, accion.lugares[0])
        if p.paso.accion != manda:
            otro = mundo.gente.get(p.paso.con)
            _cambiar(mundo, p, accion, rincon, minuto, 60)
            if otro is not None and otro.paso.con == clave:
                # Se le fue el compañero: vuelve a lo suyo.
                _cambiar(mundo, otro, ACCIONES["descansar"], lugar_de(otro.clave, "casa"), minuto, 3)
        else:
            p.hasta = minuto + timedelta(minutes=60)
    _a_ver(mundo, reales, minuto)
    # Después, los que terminaron lo suyo eligen (en un orden que cambia, así no gana siempre el mismo).
    orden = sorted(mundo.gente, key=lambda c: azar("orden", c, minuto))
    for clave in orden:
        p = mundo.gente[clave]
        if obligada(clave, reales.get(clave), minuto) is None and minuto >= p.hasta:
            if p.paso.con and mundo.gente[p.paso.con].paso.con == clave and mundo.gente[p.paso.con].hasta > minuto:
                continue
            _elegir(mundo, p, minuto)


# ---------------------------------------------------------------------------
# El mundo del servidor
# ---------------------------------------------------------------------------

_mundo: dict[str, Mundo | None] = {"actual": None}


def ponerse_al_dia(ahora: datetime, reales: dict[str, Real], claves: tuple[str, ...]) -> Mundo:
    """El mundo de este proceso, avanzado hasta ahora (de a un minuto desde la última vez). Si es la
    primera vez o pasó más de un día, arranca un rato antes de ahora."""
    minuto = ahora.replace(second=0, microsecond=0)
    mundo = _mundo["actual"]
    if mundo is None or set(mundo.gente) != set(claves) or not (
            timedelta(0) <= minuto - mundo.minuto <= timedelta(minutes=MAX_PONERSE_AL_DIA_MIN)):
        mundo = arrancar(minuto - timedelta(minutes=ARRANQUE_MIN), claves)
    while mundo.minuto < minuto:
        un_minuto(mundo, reales)
    _mundo["actual"] = mundo
    return mundo


def _como_json(paso: Paso, antes: Paso | None) -> dict:
    return {"desde": paso.desde.isoformat(), "rincon": paso.rincon, "actividad": paso.actividad,
            "con": paso.con, "viene_de": antes.rincon if antes is not None else paso.rincon}


def lo_que_ve(mundo: Mundo, reales: dict[str, Real], ahora: datetime) -> dict[str, dict]:
    """De cada uno: lo que hace ahora (con de dónde viene) y lo que viene en los próximos minutos,
    para que el navegador lo anime. No cambia el mundo: lo de adelante se calcula en una copia."""
    pasos: dict[str, list[dict]] = {c: [] for c in mundo.gente}
    for clave, p in mundo.gente.items():
        if p.antes is not None and ahora - p.paso.desde <= timedelta(minutes=ATRAS_MIN):
            pasos[clave].append(_como_json(p.antes, None))
        pasos[clave].append(_como_json(p.paso, p.antes))
    adelante = copy.deepcopy(mundo)
    for _ in range(ADELANTE_MIN):
        un_minuto(adelante, reales)
        for clave, p in adelante.gente.items():
            if pasos[clave][-1]["desde"] != p.paso.desde.isoformat():
                pasos[clave].append(_como_json(p.paso, p.antes))
    return {clave: {"pasos": pasos[clave], "que": _que(p.paso)} for clave, p in mundo.gente.items()}


def _que(paso: Paso) -> str:
    """Lo que hace, para la lista («Jugando a las cartas con Bruno»). Lo de trabajar ya lo dice
    lo que avisó: acá va vacío."""
    if paso.accion == "trabajar":
        return ""
    from app.services.escuadron import POR_CLAVE  # noqa: PLC0415

    texto = paso.que
    for clave, integrante in POR_CLAVE.items():
        texto = texto.replace(f" {clave}", f" {integrante.nombre}")
    return texto


def reales_de(estados: dict[str, Any]) -> dict[str, Real]:
    """De los estados de la oficina (escuadron.leer_estados) a lo que el mundo necesita. Pura."""
    reales = {}
    for clave, e in estados.items():
        entrega = (getattr(e, "entrega", None) or {}).get("en")
        alerta = (getattr(e, "alerta", None) or {}).get("en")
        reales[clave] = Real(getattr(e, "estado", "descansando"),
                             datetime.fromisoformat(entrega) if entrega else None,
                             datetime.fromisoformat(alerta) if alerta else None)
    return reales


def mundo_de_ahora(estados: dict[str, Any], ahora: datetime) -> dict[str, dict]:
    """Lo que la ruta de la oficina manda de cada uno. Nunca rompe la oficina: si algo falla,
    vacío (y el navegador dibuja como antes)."""
    try:
        reales = reales_de(estados)
        mundo = ponerse_al_dia(ahora, reales, tuple(estados))
        return lo_que_ve(mundo, reales, ahora)
    except Exception:  # noqa: BLE001
        import logging  # noqa: PLC0415

        logging.getLogger(__name__).exception("escuadron_mundo: no se pudo calcular el mundo")
        return {}
