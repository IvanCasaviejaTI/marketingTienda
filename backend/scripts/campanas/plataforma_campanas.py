#!/usr/bin/env python3
"""Valentina y la plataforma: el resultado de la corrida de campañas del día, los banners, sus
lecturas, sus aprendizajes y los mails que ya contestó.

La corrida la hace el servidor de la plataforma de lunes a viernes a las 7:30. La rutina de la nube
entra con la cuenta de Valentina (permiso campanas_competencia.leer), con las mismas variables que
la de Clientes VIP: VIP_API (la dirección de la API, terminada en /api/v1), VIP_EMAIL y VIP_CLAVE.
Las pone la rutina en cada comando; no van en el repo (es público) y nunca se muestran.

    python plataforma_campanas.py estado [--fecha AAAA-MM-DD]
    python plataforma_campanas.py esperar [--fecha F] [--minutos 30]    # hasta que la corrida termine
    python plataforma_campanas.py bajar --destino $S [--fecha F] [--dias 10] [--tope 150] [--sin-oficina]
    python plataforma_campanas.py subir-dia --dia $S/campanas_F.json [--resumen $S/resumen.json]
    python plataforma_campanas.py subir-lecturas $S/mis_lecturas.json
    python plataforma_campanas.py bajar-archivo aprendizajes.md $S/aprendizajes.md
    python plataforma_campanas.py subir-archivo $S/aprendizajes.md aprendizajes.md
    python plataforma_campanas.py entregar ["Mandé las campañas de hoy a marketing"] [--alerta "Falta Ta-Ta"]
    python plataforma_campanas.py presentacion --dia $S/campanas_F.json --destino $S [--fecha F]   # los lunes

«bajar» deja en $S: campanas_F.json y .xlsx (si la corrida del día está), historial/ (los días
anteriores), lecturas.json (lo que ya leyó), banners_para_leer/<huella>.jpg (los que no leyó) y
plataforma.json (qué se bajó y si el historial anduvo). Sin dependencias: solo la biblioteca estándar.

«presentacion» (los lunes, 15/12/2026) baja lo que necesita presentacion_gdu.py: secciones.json (la
sección de cada campaña, la que calcula la plataforma con el catálogo de Tienda) y en banners_gdu/ los
banners de TODAS las campañas de Disco, Devoto y Géant del día, también los que Valentina ya leyó. Con
poco plazo y sin reintentos: si la plataforma no contesta, la presentación sale con lo que haya.

«esperar», «bajar» y «subir-dia» además le cuentan a la oficina del Escuadrón Lechuza qué está
haciendo Valentina (EN_LA_OFICINA), para que la vean trabajando. Si la plataforma no lo acepta, el
comando sigue igual. Con --sin-oficina («estado», «esperar» y «bajar») no le cuentan nada: el turno de
correo baja el día solo para contestar una respuesta a las campañas (21/12/2026), y la oficina no tiene que
mostrar a Valentina «Leyendo las campañas de la competencia de hoy» una hora y media.

«entregar» (después del mail a marketing, 14/12/2026) deja en su escritorio de la oficina lo que
entregó hoy y, con --alerta, un cartel si algo faltó («» lo saca; sin --alerta, la entrega lo saca
solo). Tampoco frena nada: si la plataforma no lo acepta, lo dice y sale con 0.
"""
from __future__ import annotations

import argparse
import datetime as dt
import http.client
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# «sin corrida»: hoy no toca o nadie la va a correr (no tiene sentido esperar).
ESTADOS_FINALES = ("terminada", "fallo", "sin corrida")
# Lo que la oficina del Escuadrón muestra de Valentina en cada paso, y por cuántos minutos (después,
# vuelve a descansar sola).
EN_LA_OFICINA = {
    "esperar": ("Esperando la corrida de las campañas de hoy", 40),
    "bajar": ("Leyendo las campañas de la competencia de hoy", 90),
    "subir-dia": ("Mandándole a marketing las campañas de hoy", 30),
}
# Lo que deja en su escritorio con «entregar», si no se dice otra cosa.
ENTREGA = "Mandé las campañas de hoy a marketing"
UY = dt.timezone(dt.timedelta(hours=-3))
# Las cadenas de la presentación de los lunes (presentacion_gdu.GDU, sin tildes ni mayúsculas).
GDU_PRESENTACION = ("disco", "devoto", "geant")
HUELLA = re.compile(r"^[0-9a-f]{40}$")


class ErrorDePlataforma(Exception):
    pass


# Lo que puede tirar un pedido lento o cortado y urllib no envuelve en URLError (TimeoutError,
# ConnectionResetError, RemoteDisconnected, IncompleteRead) o una respuesta que no es JSON: en la bajada
# de la presentación de los lunes cuenta como una falla y no corta lo demás.
FALLAS_DE_LA_BAJADA = (ErrorDePlataforma, OSError, http.client.HTTPException, ValueError)


def hoy_uy() -> str:
    return dt.datetime.now(UY).date().isoformat()


class Plataforma:
    agente = "escuadron-lechuza-valentina-campanas"  # cómo se presenta (la de los precios, plataforma_precios.py)

    def __init__(self, api: str, email: str, clave: str, abrir=urllib.request.urlopen):
        self.api, self.email, self.clave, self.abrir = api.rstrip("/"), email, clave, abrir
        self.token: str | None = None

    @classmethod
    def desde_el_entorno(cls) -> "Plataforma":
        faltan = [v for v in ("VIP_API", "VIP_EMAIL", "VIP_CLAVE") if not os.environ.get(v)]
        if faltan:
            raise ErrorDePlataforma(f"Faltan {', '.join(faltan)} (están en las instrucciones de la rutina).")
        return cls(os.environ["VIP_API"], os.environ["VIP_EMAIL"], os.environ["VIP_CLAVE"])

    def pedir(self, metodo: str, ruta: str, cuerpo=None, crudo: bool = False, texto: str | None = None,
              timeout: int = 120, intentos: int = 3):
        if self.token is None and ruta != "/auth/login":
            self.entrar()
        datos, tipo = None, None
        if cuerpo is not None:
            datos, tipo = json.dumps(cuerpo, ensure_ascii=False).encode("utf-8"), "application/json"
        elif texto is not None:
            datos, tipo = texto.encode("utf-8"), "text/plain; charset=utf-8"
        req = urllib.request.Request(self.api + ruta, data=datos, method=metodo)
        req.add_header("User-Agent", self.agente)
        if tipo:
            req.add_header("Content-Type", tipo)
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        for intento in range(intentos):
            try:
                with self.abrir(req, timeout=timeout) as r:
                    contenido = r.read()
                    return contenido if crudo else (json.loads(contenido) if contenido else {})
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                if e.code >= 500 and intento < intentos - 1:
                    time.sleep(5)
                    continue
                detalle = e.read().decode("utf-8", "replace")[:300]
                raise ErrorDePlataforma(f"La plataforma respondió {e.code} en {ruta}: {detalle}")
            except urllib.error.URLError as e:
                if intento < intentos - 1:
                    time.sleep(5)
                    continue
                raise ErrorDePlataforma(f"No se pudo llegar a la plataforma ({type(e.reason).__name__}). "
                                        "¿La red del entorno deja pasar su dominio?")
        return None

    def contar(self, que_hace: str, minutos: int, estado: str = "trabajando", *, entrega: str | None = None,
               enlace: str | None = None, alerta: str | None = None) -> bool:
        """Le cuenta a la oficina del Escuadrón qué está haciendo Valentina y, si se pasa, lo que entregó
        (con un enlace a una pantalla de la plataforma) o un cartel. Es para que la vean: nunca frena el
        trabajo (una sola vez, con poco plazo, y si falla, sigue)."""
        cuerpo = {"estado": estado, "que_hace": que_hace, "minutos": minutos}
        cuerpo.update({k: v for k, v in (("entrega", entrega), ("enlace", enlace), ("alerta", alerta)) if v is not None})
        try:
            r = self.pedir("PUT", "/escuadron/estado/valentina", cuerpo, timeout=15, intentos=1)
            return r is not None
        except Exception:
            return False

    def entrar(self) -> None:
        r = self.pedir("POST", "/auth/login", {"email": self.email, "password": self.clave}, timeout=120)
        self.token = (r or {}).get("access_token")
        if not self.token:
            raise ErrorDePlataforma("No se pudo entrar a la plataforma con la cuenta de la rutina.")

    # ------------------------------------------------------------------ lo del día

    def estado(self, fecha: str) -> dict:
        return self.pedir("GET", f"/campanas/estado?fecha={fecha}") or {}

    def esperar(self, fecha: str, minutos: float = 30, cada: float = 30, reloj=time.monotonic,
                dormir=time.sleep, avisar=print) -> dict:
        """Hasta que la corrida del día terminó (bien o mal) o pasan `minutos`."""
        hasta = reloj() + minutos * 60
        ultimo = None
        while True:
            e = self.estado(fecha)
            if e.get("estado") != ultimo:
                ultimo = e.get("estado")
                avisar(f"=== La corrida de la plataforma: {ultimo}", flush=True)
            if e.get("estado") in ESTADOS_FINALES or reloj() >= hasta:
                return e
            dormir(cada)

    def bajar(self, fecha: str, destino: Path, dias: int = 10, tope: int = 150) -> dict:
        destino.mkdir(parents=True, exist_ok=True)
        resumen = {"fecha": fecha, "dia": False, "historial": "ok", "banners_bajados": 0}
        dia = self.pedir("GET", f"/campanas/dia?fecha={fecha}")
        if dia is not None:
            (destino / f"campanas_{fecha}.json").write_text(json.dumps(dia, ensure_ascii=False, indent=1),
                                                            encoding="utf-8")
            resumen["dia"] = True
            excel = self.pedir("GET", f"/campanas/excel?fecha={fecha}", crudo=True)
            if excel:
                (destino / f"campanas_{fecha}.xlsx").write_bytes(excel)
        # El historial: los días anteriores, para «Nuevas hoy» y el resumen. Un reintento si falla.
        for intento in range(2):
            try:
                self._bajar_historial(fecha, destino / "historial", dias)
                resumen["historial"] = "ok"
                break
            except ErrorDePlataforma as e:
                resumen["historial"] = f"fallo: {e}"
        lecturas = self.pedir("GET", "/campanas/lecturas") or {}
        (destino / "lecturas.json").write_text(json.dumps(lecturas, ensure_ascii=False, indent=1), encoding="utf-8")
        if dia is not None:
            carpeta = destino / "banners_para_leer"
            carpeta.mkdir(exist_ok=True)
            lista = self.pedir("GET", f"/campanas/banners?fecha={fecha}") or []
            for b in [b for b in lista if not b.get("leida") and b.get("guardada")][:tope]:
                img = self.pedir("GET", f"/campanas/banners/{b['huella']}", crudo=True)
                if img:
                    (carpeta / f"{b['huella']}.jpg").write_bytes(img)
                    resumen["banners_bajados"] += 1
        (destino / "plataforma.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding="utf-8")
        return resumen

    def para_la_presentacion(self, fecha: str, dia: Path, destino: Path, plazo: int = 20, max_fallas: int = 3) -> dict:
        """Lo que necesita la presentación de GDU de los lunes (presentacion_gdu.py): las secciones del día
        y los banners de todas las campañas de Disco, Devoto y Géant («bajar» trae solo los que Valentina no
        leyó). No pide lo que ya está (en banners_gdu/, en banners_para_leer/ o, en lo completado desde la
        nube, en su archivo). Con `plazo` segundos y sin reintentos; después de `max_fallas` seguidas no
        insiste (Render a veces se cae): la presentación sale con lo que haya. Un banner que tarda más que el
        plazo o una conexión que se corta (FALLAS_DE_LA_BAJADA) es una falla más, no corta la bajada."""
        r = {"secciones": False, "banners_bajados": 0, "ya_estaban": 0, "no_guardados": 0, "fallaron": 0}
        try:
            if self.token is None:
                self.entrar()  # si no se puede entrar, no se pide nada más
            secciones = self.pedir("GET", f"/campanas/secciones?fecha={fecha}", timeout=plazo, intentos=1)
        except FALLAS_DE_LA_BAJADA as e:
            if self.token is None:
                r["error"] = f"{type(e).__name__}: {str(e)[:200]}"
                return r
            secciones = None
        if isinstance(secciones, dict):
            (destino / "secciones.json").write_text(json.dumps(secciones, ensure_ascii=False), encoding="utf-8")
            r["secciones"] = True
        carpeta = destino / "banners_gdu"
        carpeta.mkdir(parents=True, exist_ok=True)
        ya = (carpeta, destino / "banners_para_leer")
        huellas: dict[str, str] = {}
        for f in json.loads(dia.read_text(encoding="utf-8")).get("promos") or []:
            cadena = unicodedata.normalize("NFKD", str(f.get("cadena") or "")).encode("ascii", "ignore").decode().lower()
            h = str(f.get("imagen_hash") or "")
            if cadena in GDU_PRESENTACION and HUELLA.match(h):
                huellas.setdefault(h, str(f.get("imagen_local") or ""))
        seguidas = 0
        for h, local in huellas.items():
            if any((c / f"{h}.jpg").is_file() for c in ya) or (local and Path(local).is_file()):
                r["ya_estaban"] += 1
                continue
            if seguidas >= max_fallas:
                r["fallaron"] += 1
                continue
            try:
                img = self.pedir("GET", f"/campanas/banners/{h}", crudo=True, timeout=plazo, intentos=1)
            except FALLAS_DE_LA_BAJADA:
                seguidas += 1
                r["fallaron"] += 1
                continue
            seguidas = 0
            if img:
                (carpeta / f"{h}.jpg").write_bytes(img)
                r["banners_bajados"] += 1
            else:
                r["no_guardados"] += 1
        return r

    def _bajar_historial(self, fecha: str, carpeta: Path, dias: int) -> None:
        guardados = self.pedir("GET", "/campanas/dias")
        if guardados is None:
            raise ErrorDePlataforma("la lista de días no respondió")
        carpeta.mkdir(parents=True, exist_ok=True)
        for d in [x for x in guardados if x < fecha][-dias:]:
            datos = self.pedir("GET", f"/campanas/dia?fecha={d}")
            if datos is None:
                raise ErrorDePlataforma(f"no se pudo bajar el día {d}")
            (carpeta / f"{d}.json").write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")

    def subir_dia(self, dia: Path, resumen: Path | None = None) -> dict:
        datos = json.loads(dia.read_text(encoding="utf-8"))
        cuerpo = {"dia": datos}
        if resumen and resumen.is_file():
            cuerpo["resumen"] = json.loads(resumen.read_text(encoding="utf-8"))
        return self.pedir("PUT", f"/campanas/dia?fecha={datos['fecha']}", cuerpo, timeout=300) or {}

    def subir_lecturas(self, ruta: Path) -> dict:
        return self.pedir("PUT", "/campanas/lecturas", json.loads(ruta.read_text(encoding="utf-8"))) or {}

    def bajar_archivo(self, nombre: str, destino: Path) -> bool:
        datos = self.pedir("GET", f"/campanas/archivos/{urllib.parse.quote(nombre)}", crudo=True)
        if datos is None:
            return False
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(datos)
        return True

    def subir_archivo(self, origen: Path, nombre: str) -> dict:
        return self.pedir("PUT", f"/campanas/archivos/{urllib.parse.quote(nombre)}",
                          texto=origen.read_text(encoding="utf-8")) or {}


def main(argv=None, plataforma: Plataforma | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nombre in ("estado", "esperar", "bajar"):
        p = sub.add_parser(nombre)
        p.add_argument("--fecha", help="AAAA-MM-DD; por defecto, hoy en Uruguay")
        if nombre == "esperar":
            p.add_argument("--minutos", type=float, default=30)
        if nombre == "bajar":
            p.add_argument("--destino", required=True)
            p.add_argument("--dias", type=int, default=10)
            p.add_argument("--tope", type=int, default=150)
        p.add_argument("--sin-oficina", action="store_true",
                       help="no le cuenta a la oficina qué hace Valentina (el turno de correo, que solo lee para "
                            "contestar)")
    s = sub.add_parser("subir-dia")
    s.add_argument("--dia", required=True)
    s.add_argument("--resumen")
    sl = sub.add_parser("subir-lecturas")
    sl.add_argument("ruta")
    ba = sub.add_parser("bajar-archivo")
    ba.add_argument("nombre", choices=["aprendizajes.md", "procesados.txt"])
    ba.add_argument("destino")
    sa = sub.add_parser("subir-archivo")
    sa.add_argument("origen")
    sa.add_argument("nombre", choices=["aprendizajes.md", "procesados.txt"])
    en = sub.add_parser("entregar")
    en.add_argument("titulo", nargs="?", default=ENTREGA)
    en.add_argument("--alerta", help="un cartel en su escritorio si algo faltó («» lo saca)")
    pr = sub.add_parser("presentacion", help="los lunes: las secciones y todos los banners de GDU del día")
    pr.add_argument("--fecha", help="AAAA-MM-DD; por defecto, hoy en Uruguay")
    pr.add_argument("--dia", required=True, help="el campanas_F.json del día")
    pr.add_argument("--destino", required=True, help="la carpeta del día ($S)")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    try:
        p = plataforma or Plataforma.desde_el_entorno()
        fecha = getattr(a, "fecha", None) or hoy_uy()
        if a.cmd in EN_LA_OFICINA and not getattr(a, "sin_oficina", False):
            p.contar(*EN_LA_OFICINA[a.cmd])
        if a.cmd == "estado":
            print(json.dumps(p.estado(fecha), ensure_ascii=False, indent=1))
        elif a.cmd == "esperar":
            e = p.esperar(fecha, a.minutos)
            print(json.dumps(e, ensure_ascii=False, indent=1))
            return 0 if e.get("estado") == "terminada" else 3
        elif a.cmd == "bajar":
            print(json.dumps(p.bajar(fecha, Path(a.destino), a.dias, a.tope), ensure_ascii=False))
        elif a.cmd == "subir-dia":
            print(json.dumps(p.subir_dia(Path(a.dia), Path(a.resumen) if a.resumen else None), ensure_ascii=False))
        elif a.cmd == "subir-lecturas":
            print(json.dumps(p.subir_lecturas(Path(a.ruta)), ensure_ascii=False))
        elif a.cmd == "entregar":
            if p.contar("", 1, "descansando", entrega=a.titulo, enlace="", alerta=a.alerta):
                print(f"En la oficina: {a.titulo}" + (f" (con el cartel: {a.alerta})" if a.alerta else ""))
            else:
                print("La oficina no lo tomó (el trabajo sigue igual).")
        elif a.cmd == "presentacion":  # nunca frena: la presentación sale con lo que haya
            print(json.dumps(p.para_la_presentacion(fecha, Path(a.dia), Path(a.destino)), ensure_ascii=False))
        elif a.cmd == "bajar-archivo":
            print(f"Bajado {a.nombre}" if p.bajar_archivo(a.nombre, Path(a.destino))
                  else f"Todavía no hay {a.nombre} en la plataforma")
        else:
            print(json.dumps(p.subir_archivo(Path(a.origen), a.nombre), ensure_ascii=False))
    except ErrorDePlataforma as e:
        print(f"!!! {e}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
