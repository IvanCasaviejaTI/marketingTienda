"""La marca de la persona en cada placa: «Está bien» o «Está mal» (tarjeta #20, 15/12/2026).

Ramiro valida cada placa y dice cómo salió (Bien, Con avisos, Con diferencias, Sin pareja). La persona
que la revisa puede decir lo suyo: que la placa está bien o que está mal y, si está mal, qué estaba mal
(un texto corto y opcional). Puede cambiar la marca cuando quiera; vale la última.

Cuando lo que dice la persona no es lo que dijo Ramiro, o cuando dice qué estaba mal, queda una señal
`validacion_corregida` para Ramiro (agente_senales, la misma tabla que usan Precios, Finanzas y Cenefas;
ver app/services/agentes.py y el skill aprender-de-la-plataforma). Las validaciones se borran solas a las
RRSS_RETENCION_HORAS horas (services/rrss/retencion.py) y la señal no: por eso guarda, sin la imagen,
lo justo para aprender (qué leyó y qué marcó Ramiro, qué dijo la persona).

La marca vive en `resultado["marca"]` de la placa (se va con ella). Todo lo de acá es puro.
"""
from __future__ import annotations

from datetime import datetime, timezone

AMBITO = "rrss"
TIPO = "validacion_corregida"
MAX_QUE_ESTABA_MAL = 300
# Lo que va en la señal de cada fila: alcanza para entender qué leyó y qué marcó Ramiro.
MAX_FILAS = 12
MAX_TEXTO_FILA = 160

# Cómo salió la placa para Ramiro, dicho como lo dice la persona. «Con avisos» es una duda: cualquier
# cosa que diga la persona la resuelve, así que siempre enseña algo.
_LO_QUE_DIJO_RAMIRO = {"ok": "bien", "diferencias": "mal", "sin_match": "mal", "avisos": "dudas"}


def se_puede_marcar(estado: str) -> bool:
    """Solo una placa validada: una que dio error no tiene nada de Ramiro para juzgar."""
    return estado in _LO_QUE_DIJO_RAMIRO


def dijo_ramiro(estado: str) -> str:
    """«bien», «mal» o «dudas»."""
    return _LO_QUE_DIJO_RAMIRO.get(estado, "mal")


def limpiar(texto: str | None) -> str:
    return " ".join((texto or "").split())[:MAX_QUE_ESTABA_MAL]


def ensena(estado: str, correcta: bool, que_estaba_mal: str) -> bool:
    """Si la marca le enseña algo a Ramiro: cuando no coincide con lo que dijo él, o cuando la persona
    dice qué estaba mal (puede no ser lo que marcó él). Que diga «Está bien» de una placa que él dio
    por buena no enseña nada y solo haría ruido."""
    return ("bien" if correcta else "mal") != dijo_ramiro(estado) or (not correcta and bool(que_estaba_mal))


def _corto(valor) -> str | None:
    if valor is None:
        return None
    texto = " ".join(str(valor).split())
    return texto[:MAX_TEXTO_FILA] if texto else ""


def _filas(resultado: dict) -> list[dict]:
    """Lo que leyó Ramiro y lo que marcó: primero lo que no coincidía, después lo que sí (sin recortes)."""
    filas = list(resultado.get("filas") or [])
    filas.sort(key=lambda f: f.get("estado") == "ok")
    salida = []
    for f in filas[:MAX_FILAS]:
        fila = {"que": f.get("etiqueta") or f.get("campo"), "como_salio": f.get("estado"),
                "dice_la_placa": _corto(f.get("placa")), "dice_la_fuente": _corto(f.get("mailing"))}
        if f.get("nota"):
            fila["nota"] = _corto(f.get("nota"))
        salida.append(fila)
    return salida


def detalle(*, mailing: dict, nombre_mailing: str, nombre_archivo: str, formato: str, estado: str,
            resultado: dict, correcta: bool, que_estaba_mal: str, antes: dict | None) -> dict:
    """Lo que queda en la señal: sin la imagen, sin recortes y sin quién la marcó (eso va aparte, como
    un número). `antes` es la marca anterior, si la persona la cambió."""
    match = resultado.get("match") or {}
    indice = match.get("indice")
    productos = mailing.get("productos") or []
    producto = productos[indice].get("descripcion") if indice is not None and 0 <= indice < len(productos) else None
    persona = "bien" if correcta else "mal"
    d = {
        "fuente": nombre_mailing,
        "con": "planilla" if mailing.get("origen") == "planilla" else "mailing",
        "placa": nombre_archivo,
        "formato": formato,
        "producto": _corto(producto),
        "dijo_ramiro": estado,
        "con_duda": bool(match.get("duda")),
        "lo_que_leyo_y_marco": _filas(resultado),
        "dijo_la_persona": persona,
        "que_estaba_mal": que_estaba_mal,
        # Si la persona dijo lo mismo que Ramiro (vale por lo que escribió en «qué estaba mal»).
        "coincide": persona == dijo_ramiro(estado),
    }
    if antes is not None:
        d["antes_dijo"] = "bien" if antes.get("correcta") else "mal"
    return d


def nueva(correcta: bool, que_estaba_mal: str, user_id: int, senal_id: int | None) -> dict:
    """La marca como se guarda en la placa (`resultado["marca"]`)."""
    return {"correcta": bool(correcta), "que_estaba_mal": "" if correcta else que_estaba_mal,
            "user_id": user_id, "senal_id": senal_id, "cuando": datetime.now(timezone.utc).isoformat()}


def publica(marca: dict | None) -> dict | None:
    """La marca como la ve la pantalla: sin quién ni la señal."""
    if not marca:
        return None
    return {"correcta": bool(marca.get("correcta")), "que_estaba_mal": marca.get("que_estaba_mal") or "",
            "cuando": marca.get("cuando")}
