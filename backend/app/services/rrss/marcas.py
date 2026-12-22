"""La marca de la persona en cada placa: «Está bien» o «Está mal» (tarjeta #20, 15/12/2026).

Ramiro valida cada placa y dice cómo salió (Bien, Con avisos, Con diferencias, Sin pareja). La persona
que la revisa puede decir lo suyo: que la placa está bien o que está mal y, si está mal, qué estaba mal
(un texto corto y opcional). Puede cambiar la marca cuando quiera; vale la última. Se marca con el lote
terminado: al cerrarlo, la regla de las adaptaciones puede cambiar el estado de una placa.

Cuando lo que dice la persona no es lo que dijo Ramiro, o cuando dice qué estaba mal, queda una señal
`validacion_corregida` para Ramiro (agente_senales, la misma tabla que usan Precios, Finanzas y Cenefas;
ver app/services/agentes.py y el skill aprender-de-la-plataforma). Las validaciones se borran solas a las
RRSS_RETENCION_HORAS horas (services/rrss/retencion.py) y la señal no: por eso guarda, sin la imagen,
lo justo para aprender (qué leyó y qué marcó Ramiro, qué dijo la persona).

Lo que «dijo Ramiro» es lo que leyó en la placa, sin las filas del lote (22/12/2026): la de las
adaptaciones la escribe al cerrar una regla fija sobre el conjunto (comparador.aplicar_avisos_del_lote,
rrss_reglas.json, la decidió Ivan), no algo que él haya leído. Si contara, un «Está bien» en una placa
de un producto con 1 adaptación le enseñaba que fue demasiado estricto, o que pidiera aflojar la regla.

La marca vive en `resultado["marca"]` de la placa (se va con ella) y guarda, además, lo que Ramiro ya
revisó de esa placa (`ramiro_sabe`): así, si la persona cambia de idea después, le llega el cambio.
Todo lo de acá es puro.
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.services.rrss.comparador import GRUPO_DEL_LOTE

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


def _propias(resultado: dict) -> list[dict]:
    """Las filas que salieron de lo que Ramiro leyó en la placa: sin las del lote."""
    return [f for f in (resultado.get("filas") or []) if f.get("grupo") != GRUPO_DEL_LOTE]


def lo_que_leyo(estado: str, resultado: dict) -> str:
    """Cómo salió la placa por lo que Ramiro leyó en ella, sin las reglas del lote: lo mismo que
    comparador.estado_de_la_placa sin esas filas. «sin_match» y «error» no dependen del lote."""
    if estado not in ("ok", "avisos", "diferencias"):
        return estado
    propias = _propias(resultado)
    if any(f.get("severidad") == "error" for f in propias):
        return "diferencias"
    if any(f.get("severidad") == "aviso" for f in propias):
        return "avisos"
    return "ok"


def regla_del_lote(resultado: dict) -> list[str]:
    """Lo que marcó la regla del lote en esta placa (hoy, faltan o sobran adaptaciones), si marcó algo."""
    return [_corto(f.get("placa")) or "" for f in (resultado.get("filas") or [])
            if f.get("grupo") == GRUPO_DEL_LOTE and f.get("severidad")]


def limpiar(texto: str | None) -> str:
    return " ".join((texto or "").split())[:MAX_QUE_ESTABA_MAL]


def ensena(estado: str, correcta: bool, que_estaba_mal: str) -> bool:
    """Si la marca le enseña algo a Ramiro: cuando no coincide con lo que dijo él, o cuando la persona
    dice qué estaba mal (puede no ser lo que marcó él). Que diga «Está bien» de una placa que él dio
    por buena no enseña nada y solo haría ruido. `estado` es el de lo que leyó (`lo_que_leyo`)."""
    return ("bien" if correcta else "mal") != dijo_ramiro(estado) or (not correcta and bool(que_estaba_mal))


def lo_que_sabe_ramiro(antes: dict | None, revisada: bool | None) -> dict | None:
    """Lo último que Ramiro revisó de esta placa: lo que decía la marca cuya señal ya revisó, o lo que ya
    sabía antes de esa marca. None si nunca revisó nada de ella.

    `antes` es la marca anterior y `revisada` dice si su señal ya la revisó (None si no dejó señal o ya no
    está). Una señal no se cambia nunca (agentes.senal_que_cambia), así que lo que revisó es exactamente
    lo que decía esa marca."""
    if not antes:
        return None
    if revisada:
        return {"correcta": bool(antes.get("correcta")), "que_estaba_mal": antes.get("que_estaba_mal") or ""}
    return antes.get("ramiro_sabe")


def hace_falta_senal(estado: str, correcta: bool, que_estaba_mal: str, sabe: dict | None) -> bool:
    """Si la marca nueva tiene que llegarle a Ramiro.

    - Si ya revisó algo de esta placa, solo si ahora dice otra cosa que lo que revisó, aunque coincida con
      él: de lo anterior pudo haber sacado una nota que ya no vale.
    - Si no, solo si enseña algo (`ensena`)."""
    if sabe is not None:
        return (bool(sabe.get("correcta")), sabe.get("que_estaba_mal") or "") != (bool(correcta), que_estaba_mal)
    return ensena(estado, correcta, que_estaba_mal)


def _corto(valor) -> str | None:
    if valor is None:
        return None
    texto = " ".join(str(valor).split())
    return texto[:MAX_TEXTO_FILA] if texto else ""


def _filas(resultado: dict) -> list[dict]:
    """Lo que leyó Ramiro y lo que marcó: primero lo que no coincidía, después lo que sí (sin recortes).
    Sin las filas del lote: esas van aparte (`regla_del_lote`)."""
    filas = _propias(resultado)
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
            resultado: dict, correcta: bool, que_estaba_mal: str, sabe: dict | None) -> dict:
    """Lo que queda en la señal: sin la imagen, sin recortes y sin quién la marcó (eso va aparte, como
    un número). `estado` es el de la placa en la pantalla; lo que dijo Ramiro sale de lo que leyó.
    `sabe` es lo que Ramiro ya revisó de esta placa (`lo_que_sabe_ramiro`), si revisó algo."""
    match = resultado.get("match") or {}
    indice = match.get("indice")
    productos = mailing.get("productos") or []
    producto = productos[indice].get("descripcion") if indice is not None and 0 <= indice < len(productos) else None
    persona = "bien" if correcta else "mal"
    leyo = lo_que_leyo(estado, resultado)
    d = {
        "fuente": nombre_mailing,
        "con": "planilla" if mailing.get("origen") == "planilla" else "mailing",
        "placa": nombre_archivo,
        "formato": formato,
        "producto": _corto(producto),
        "dijo_ramiro": leyo,
        "con_duda": bool(match.get("duda")),
        "lo_que_leyo_y_marco": _filas(resultado),
        "dijo_la_persona": persona,
        "que_estaba_mal": que_estaba_mal,
        # Si la persona dijo lo mismo que Ramiro (vale por lo que escribió en «qué estaba mal»).
        "coincide": persona == dijo_ramiro(leyo),
    }
    lote = regla_del_lote(resultado)
    if lote:
        d["regla_del_lote"] = lote
    if sabe is not None:
        d["antes_dijo"] = "bien" if sabe.get("correcta") else "mal"
        if sabe.get("que_estaba_mal"):
            d["antes_que_estaba_mal"] = sabe["que_estaba_mal"]
    return d


def nueva(correcta: bool, que_estaba_mal: str, user_id: int, senal_id: int | None,
          sabe: dict | None = None) -> dict:
    """La marca como se guarda en la placa (`resultado["marca"]`)."""
    return {"correcta": bool(correcta), "que_estaba_mal": "" if correcta else que_estaba_mal,
            "user_id": user_id, "senal_id": senal_id, "ramiro_sabe": sabe,
            "cuando": datetime.now(timezone.utc).isoformat()}


def publica(marca: dict | None) -> dict | None:
    """La marca como la ve la pantalla: sin quién, ni la señal, ni lo que revisó Ramiro."""
    if not marca:
        return None
    return {"correcta": bool(marca.get("correcta")), "que_estaba_mal": marca.get("que_estaba_mal") or "",
            "cuando": marca.get("cuando")}
