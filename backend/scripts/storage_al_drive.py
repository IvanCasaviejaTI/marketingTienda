"""Copia al Drive del Escuadrón lo que está en los baldes del Storage de Supabase (etapa 3 de «los archivos al
Drive», 31/12/2026).

Ivan: «Supabase va a desaparecer. Todo lo que no sea Clientes VIP puede pasar al Drive». Desde esta etapa lo nuevo
ya va solo al Drive (scripts/almacen_drive.py) y lo que todavía no se copió se lee del Storage; esto lleva lo de
antes, para que el servidor deje de necesitar la clave del Storage. Plan: docs/ARCHIVOS_AL_DRIVE.md.

Para cada balde de BALDES, cada archivo del Storage:

1. si ya está en el Drive con su clave, el mismo tamaño y la misma huella (md5), no se toca; tampoco si lo del
   Drive es más nuevo (el servidor lo escribió después de pasar al Drive: nunca se pisa con lo viejo del Storage);
2. si no, se baja del Storage y se compara con lo que dice el Storage (tamaño y, si lo da, el md5);
3. se sube al Drive con la misma clave y la fecha de allá (así lo que se borra por viejo sigue su cuenta: los
   banners a los 7 días, los días de campañas al año);
4. se vuelve a bajar del Drive y se compara (tamaño y SHA-256): si no coincide, cuenta como falla.

Se puede cortar y volver a correr: lo ya copiado no se vuelve a subir. Entre archivo y archivo hay una pausa
(--pausa, 0,35 s): el Drive aguanta unas 3 escrituras por segundo sostenidas por cuenta. No borra nada del
Storage: el Storage se va con Supabase.

No se copian:
- lo de Clientes VIP (una captura de una pantalla de Clientes VIP, almacen_drive.prohibida): se queda en el Storage;
- el balde precios-semana: son los Excel de la última semana, que ya están en «Precios de la competencia/<fecha>»
  del Drive (subir_precios.py, desde el 29/12/2026) y se reemplazan cada lunes.

Por defecto NO cambia nada: dice qué copiaría, cuántos archivos y cuántos MB. Con --aplicar, copia.

    --baldes campanas-competencia,packaging-archivos   solo esos (de BALDES)
    --tope 50                                          a lo sumo tantos archivos por balde en esta corrida
    --pausa 0.35                                       segundos entre archivo y archivo

Uso, desde backend/, en la consola de Render (`core-tienda-api` → Shell: tiene la clave del Storage y el permiso del
Drive) o en una PC con las dos (el permiso del Drive de autorizar_drive.py):

    python -m scripts.storage_al_drive              # qué copiaría
    python -m scripts.storage_al_drive --aplicar    # copia todo

Sale con 0 si quedó todo copiado (o no había nada), 1 si algo falló (se vuelve a correr y sigue) y 2 si falta la
clave del Storage o el permiso del Drive. Nunca escribe una clave, un token ni la dirección del Storage.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import almacen_drive as ad  # noqa: E402
import drive_escuadron as de  # noqa: E402

BALDES = tuple(ad.CARPETAS)
NO_SE_COPIA = {"precios-semana": "son los Excel de la última semana: ya están en «Precios de la competencia/<fecha>» "
                                 "del Drive y se reemplazan cada lunes"}
YA = "ya está"
COPIAR = "copiar"
VIP = "Clientes VIP: se queda en el Storage"


@dataclass
class Cuenta:
    balde: str
    archivos: int = 0
    ya: int = 0
    copiar: int = 0
    copiados: int = 0
    vip: int = 0
    fallas: list[str] = field(default_factory=list)
    mb_copiar: float = 0.0

    def resumen(self) -> dict:
        return {"balde": self.balde, "archivos": self.archivos, "ya_estaban": self.ya, "a_copiar": self.copiar,
                "copiados": self.copiados, "clientes_vip": self.vip, "fallas": len(self.fallas),
                "mb_a_copiar": round(self.mb_copiar, 2)}


def ya_esta(o: ad.Objeto, d: ad.Objeto | None) -> bool:
    """Si lo del Drive (`d`) ya sirve: es el mismo archivo (tamaño y, si los dos lo dicen, md5) o es más nuevo que el
    del Storage (lo escribió el servidor después de pasar al Drive: las lecturas de Valentina, un estado). Nunca se
    pisa lo nuevo del Drive con lo viejo del Storage. Pura."""
    if d is None:
        return False
    if d.n == o.n and not (o.md5 and d.md5 and o.md5 != d.md5):
        return True
    return bool(d.modificado and o.modificado and d.modificado >= o.modificado)


def que_hacer(balde: str, en_storage: list[ad.Objeto], en_drive: dict[str, ad.Objeto]) -> list[tuple[ad.Objeto, str]]:
    """Qué se hace con cada archivo del Storage: YA (ya_esta), COPIAR o VIP. Pura."""
    out = []
    for o in en_storage:
        if ad.prohibida(balde, o.clave):
            out.append((o, VIP))
            continue
        out.append((o, YA if ya_esta(o, en_drive.get(o.clave)) else COPIAR))
    return out


def copiar_uno(s3: ad.BaldeS3, drive: ad.Balde, o: ad.Objeto) -> ad.Objeto | None:
    """Mira de nuevo el Drive (el servidor pudo escribir esa clave mientras corre la copia: entonces no se toca),
    baja del Storage, comprueba, sube al Drive con la fecha de allá y comprueba lo que quedó en el Drive. None si no
    hizo falta."""
    if ya_esta(o, drive.fresco(o.clave)):
        return None
    datos = s3.leer(o.clave)
    if datos is None:
        raise ad.YaNoEsta(o.clave)
    if (o.n is not None and len(datos) != o.n) or (o.md5 and ad.md5(datos) != o.md5):
        raise ad.ArchivoRoto(f"{o.clave}: lo que bajó del Storage no es lo que dice el Storage")
    nuevo = drive.guardar(o.clave, datos, ad.tipo_de(o.clave), modificado=o.modificado)
    vuelta = bytes(drive.donde.bajar(nuevo.id))
    if hashlib.sha256(vuelta).digest() != hashlib.sha256(datos).digest():
        raise ad.ArchivoRoto(f"{o.clave}: lo que quedó en el Drive no es lo que se subió")
    return nuevo


def un_balde(balde: str, s3: ad.BaldeS3, drive: ad.Balde, aplicar: bool, tope: int | None, pausa: float,
             avisar=print, dormir=time.sleep) -> Cuenta:
    cuenta = Cuenta(balde)
    en_storage = s3.listar("")
    en_drive = {o.clave: o for o in drive.listar("")}
    cuenta.archivos = len(en_storage)
    hechos = 0
    for o, que in que_hacer(balde, en_storage, en_drive):
        if que == YA:
            cuenta.ya += 1
            continue
        if que == VIP:
            cuenta.vip += 1
            continue
        cuenta.copiar += 1
        cuenta.mb_copiar += (o.n or 0) / 1_048_576
        if not aplicar or (tope is not None and hechos >= tope):
            continue
        hechos += 1
        try:
            if copiar_uno(s3, drive, o) is None:
                cuenta.copiar -= 1
                cuenta.ya += 1
                cuenta.mb_copiar -= (o.n or 0) / 1_048_576
                continue
            cuenta.copiados += 1
        except Exception as exc:  # noqa: BLE001  (sigue con el resto; se vuelve a correr y sigue)
            motivo = de.error_sin_secretos(exc) if not isinstance(exc, (ad.ArchivoRoto, ad.YaNoEsta)) else str(exc)
            cuenta.fallas.append(f"{o.clave}: {motivo}")
            avisar(f"!!! {balde}/{o.clave}: no se copió ({motivo})")
        if pausa:
            dormir(pausa)
    return cuenta


def _drive_para_el_script() -> ad.EnDrive | None:
    """El permiso del Drive de las variables de entorno (Render) o, si no están, el del archivo de autorizar_drive.py
    (una PC). None si no hay ninguno."""
    if de.hay_drive():
        return ad.EnDrive()
    if de.credenciales(de.CREDENCIALES) is not None:
        return ad.EnDrive(conectar=lambda: ad.DriveConPropiedades.conectar(archivo=de.CREDENCIALES,
                                                                          dormir=ad._pausa_corta))
    return None


def main(argv=None, donde=None, s3=None, avisar=print, dormir=time.sleep) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--aplicar", action="store_true", help="copia (sin esto, solo dice qué copiaría)")
    ap.add_argument("--baldes", help=f"solo esos, separados por coma ({', '.join(BALDES)})")
    ap.add_argument("--tope", type=int, help="a lo sumo tantos archivos por balde en esta corrida")
    ap.add_argument("--pausa", type=float, default=0.35, help="segundos entre archivo y archivo")
    a = ap.parse_args(argv)
    elegidos = [b.strip() for b in (a.baldes or ",".join(BALDES)).split(",") if b.strip()]
    for b in elegidos:
        if b in NO_SE_COPIA:
            avisar(f"=== {b}: no se copia ({NO_SE_COPIA[b]})")
        elif b not in BALDES:
            avisar(f"!!! {b}: no es un balde que se copie ({', '.join(BALDES)})")
            return 2
    elegidos = [b for b in elegidos if b in BALDES]
    if s3 is None and not ad.hay_clave_s3():
        avisar("!!! Falta la clave del Storage (PRECIOS_S3_*): no hay de dónde copiar.")
        return 2
    donde = donde or _drive_para_el_script()
    if donde is None:
        avisar("!!! Falta el permiso del Drive del Escuadrón (DRIVE_ESCUADRON_* o el archivo de autorizar_drive.py).")
        return 2
    avisar(f"=== {'Copiando' if a.aplicar else 'Qué se copiaría (no cambia nada; con --aplicar, copia)'}: "
           f"{', '.join(elegidos)}")
    cuentas = []
    for balde in elegidos:
        origen = ad.BaldeS3(balde, s3=s3)
        destino = ad.Balde(balde, donde, memoria=ad.Memoria(tope=0))
        try:
            c = un_balde(balde, origen, destino, a.aplicar, a.tope, a.pausa, avisar, dormir)
        except Exception as exc:  # noqa: BLE001  (un balde que no se pudo listar no frena a los demás)
            c = Cuenta(balde, fallas=[f"no se pudo listar ({de.error_sin_secretos(exc)})"])
            avisar(f"!!! {balde}: no se pudo listar ({de.error_sin_secretos(exc)})")
        cuentas.append(c)
        r = c.resumen()
        avisar(f"=== {balde}: {r['archivos']} archivos; ya estaban {r['ya_estaban']}; "
               + (f"copiados {r['copiados']} de {r['a_copiar']}" if a.aplicar
                  else f"copiaría {r['a_copiar']} ({r['mb_a_copiar']} MB)")
               + (f"; {r['clientes_vip']} de Clientes VIP se quedan en el Storage" if r["clientes_vip"] else "")
               + (f"; {r['fallas']} fallas" if r["fallas"] else ""))
    avisar(json.dumps({"aplicar": a.aplicar, "baldes": [c.resumen() for c in cuentas]}, ensure_ascii=False))
    if any(c.fallas for c in cuentas):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
