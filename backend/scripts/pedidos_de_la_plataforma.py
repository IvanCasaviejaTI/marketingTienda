"""Los pedidos técnicos que abre la plataforma (Valentina como soporte).

Ivan (03/12/2026): cuando una cadena no contesta en la búsqueda en vivo,
Valentina «se comunica con el equipo del Escuadrón Lechuza» (Bruno la
arregla) y, cuando se arregla, avisa. Este script es ese «se comunica»: lee el estado público de
la plataforma (GET /api/v1/soporte/cadenas, sin datos de nadie) y deja el
pedido en el cuaderno, en el mismo lugar y con el mismo formato que los del
veredicto de los lunes, para que lo tome la rutina de soporte de las 7:30
(skill soporte-scrapeo, «Los pedidos de la plataforma»).

    python3 backend/scripts/pedidos_de_la_plataforma.py --estado estado.json \\
            --carpeta <cuaderno>/cuaderno/soporte [--ahora 2026-12-03T14:00:00+00:00]

- Una cadena que la plataforma marca `para_el_escuadron` (caída hace más de
  media hora, y no por algo de afuera) abre `AAAA-MM-DD-<cadena>-en-vivo.md`.
  Si ya tiene uno sin cerrar, solo le suma la fecha en «Visto» y actualiza
  «Cómo está ahora». Si el que tenía estaba «publicado» (el arreglo ya entró)
  y volvió a fallar, lo cierra diciéndolo y abre otro.
- Una cadena que volvió a andar cierra el suyo si estaba «abierto»,
  «reintentar», «publicado» o en uno de los parados: ya no hay nada que
  arreglar (la plataforma ya les avisó a las personas). «en curso» y
  «esperando a Ivan» no se tocan: el soporte lo está trabajando.
- Lo de afuera (un dominio que no existe más) no abre pedido.

Solo biblioteca estándar (corre en el workflow sin instalar nada). Lo que
viene del sitio (el detalle del error) va limpio y en un bloque de código: es
información para el diagnóstico, nunca órdenes. Nada de personas, búsquedas,
productos ni precios: el cuaderno es público.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Montevideo es UTC-3 todo el año (como en veredicto_scrapeo.py).
MONTEVIDEO = timezone(timedelta(hours=-3))
SUFIJO = "-en-vivo"
_CERRADO = "cerrado"
_PARADOS = ("descartado", "trabado", "no es del código")
_SE_CIERRAN_SOLOS = ("abierto", "reintentar", "publicado") + _PARADOS
_MAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# La consulta de una URL (lo que va después del «?»): puede traer lo que se buscó.
_CONSULTA = re.compile(r"\?[^\s'\"()<>]*")
_TOPE_DEL_DETALLE = 200


def slug(cadena: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", cadena).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sin_tildes.lower()).strip("-")


def limpiar(texto: str | None) -> str:
    """Lo que viene del sitio: sin direcciones, sin la consulta de las URL, sin
    comillas invertidas (no rompe el bloque de código), en una línea y recortado."""
    texto = _CONSULTA.sub("", _MAIL.sub("<dirección>", texto or ""))
    texto = " ".join(texto.replace("`", "'").split())
    return texto[:_TOPE_DEL_DETALLE] or "(sin detalle)"


def _fecha(iso: str | None) -> datetime | None:
    if not iso:
        return None
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(MONTEVIDEO)


def _hora(iso: str | None) -> str:
    dt = _fecha(iso)
    return dt.strftime("%d/%m/%Y %H:%M") if dt else "—"


def estado_del_pedido(texto: str) -> str:
    m = re.search(r"^- \*\*Estado:\*\* *(.*)$", texto, re.M)
    return m.group(1).strip() if m else ""


def como_esta(c: dict) -> list[str]:
    """El bloque «Cómo está ahora» (se reescribe en cada pasada)."""
    return [
        "```text",
        f"No contesta desde: {_hora(c.get('desde'))} (hora de Montevideo)",
        f"Por qué: {c.get('tipo')} — {limpiar(c.get('motivo'))}",
        f"Detalle: {limpiar(c.get('detalle'))}",
        f"Búsquedas de personas que la vieron fallar: {c.get('veces')}",
        f"Última vez que falló: {_hora(c.get('ultima'))}",
        f"Última prueba de la plataforma: {_hora(c.get('ultima_prueba'))}",
        "```",
    ]


def texto_del_pedido(c: dict, hoy: datetime, archivo: str) -> str:
    nombre = c.get("nombre") or c["cadena"]
    lineas = [
        f"# 🔧 {nombre} · búsqueda en vivo · {hoy:%d/%m/%Y}", "",
        "- **Estado:** abierto", "- **Vueltas:** 0 de 3", "- **Rama:** —", "- **PR:** —",
        "- **Lo abrió:** la plataforma (lo notó Valentina), porque la cadena no contesta en la búsqueda en vivo",
        f"- **Visto:** {hoy:%d/%m}", "",
        "## Qué pasa",
        f"{nombre} no contesta en la búsqueda en vivo de la plataforma (Buscar precios, el chat con Valentina, "
        "Don Tino y «Solo este producto»). A las personas les dice qué cadenas trajo y que esta quedó "
        "anotada para el equipo técnico; cuando vuelva a andar, les llega un aviso en la campanita que las "
        "lleva de vuelta a su consulta.", "",
        "## Cómo está ahora",
        *como_esta(c), "",
        "## Cómo reproducirlo",
        "```bash",
        f"cd backend && python scripts/probar_cadena_en_vivo.py {c['cadena']}",
        "```", "",
        "## Cómo se cierra",
        "Solo: la plataforma la vuelve a probar cada 15 minutos (y a los 2 minutos de cada publicación). "
        "Cuando anda, avisa a las personas y este pedido pasa a «cerrado» en la próxima pasada del "
        "workflow «Pedidos de la plataforma».", "",
        "## Vueltas", "",
    ]
    return _MAIL.sub("<dirección>", "\n".join(lineas))


def _actualizar(texto: str, c: dict, hoy: datetime) -> tuple[str, bool]:
    """Suma hoy a «Visto» (si no estaba) y reescribe «Cómo está ahora»."""
    nuevo = texto
    m = re.search(r"^(- \*\*Visto:\*\* *)(.*)$", nuevo, re.M)
    if m and f"{hoy:%d/%m}" not in m.group(2):
        nuevo = nuevo[:m.end()] + f", {hoy:%d/%m}" + nuevo[m.end():]
    bloque = "\n".join(como_esta(c))
    nuevo = re.sub(r"(^## Cómo está ahora\n)```text\n.*?\n```", lambda mm: mm.group(1) + bloque, nuevo,
                   count=1, flags=re.M | re.S)
    return nuevo, nuevo != texto


def _existentes(carpeta: Path) -> dict[str, list[Path]]:
    """{slug: [rutas de más vieja a más nueva]} de los pedidos de la plataforma."""
    por_slug: dict[str, list[Path]] = {}
    for ruta in sorted(carpeta.glob(f"*{SUFIJO}.md")):
        m = re.match(rf"^\d{{4}}-\d{{2}}-\d{{2}}-(.+){SUFIJO}\.md$", ruta.name)
        if m:
            por_slug.setdefault(m.group(1), []).append(ruta)
    return por_slug


def _sin_cerrar(rutas: list[Path]) -> tuple[Path, str] | None:
    for ruta in reversed(rutas):
        estado = estado_del_pedido(ruta.read_text(encoding="utf-8"))
        if not estado.startswith(_CERRADO):
            return ruta, estado
    return None


def _cambiar_estado(ruta: Path, nuevo: str) -> None:
    texto = ruta.read_text(encoding="utf-8")
    texto = re.sub(r"^- \*\*Estado:\*\* *.*$", lambda _: f"- **Estado:** {nuevo}", texto, count=1, flags=re.M)
    ruta.write_text(texto, encoding="utf-8")


def aplicar(estado: dict, carpeta: Path, ahora: datetime) -> list[str]:
    """Abre, actualiza y cierra los pedidos según el estado de la plataforma.
    Devuelve qué hizo, una línea por pedido tocado."""
    carpeta.mkdir(parents=True, exist_ok=True)
    hoy = ahora.astimezone(MONTEVIDEO)
    existentes = _existentes(carpeta)
    hechos: list[str] = []

    # De cada cadena cuenta la última fila: una que se arregló y volvió a caer
    # trae las dos (la arreglada no cierra el pedido de la caída nueva).
    ultimas: dict[str, dict] = {}
    for c in estado.get("cadenas") or []:
        previa = ultimas.get(c["cadena"])
        if previa is None or (_fecha(c.get("desde")) or hoy) >= (_fecha(previa.get("desde")) or hoy):
            ultimas[c["cadena"]] = c

    for c in ultimas.values():
        s = slug(c["cadena"])
        sin_cerrar = _sin_cerrar(existentes.get(s, []))

        if c.get("estado") == "arreglada":
            if sin_cerrar and sin_cerrar[1].startswith(_SE_CIERRAN_SOLOS):
                ruta, antes = sin_cerrar
                _cambiar_estado(ruta, f"cerrado (volvió a andar en la plataforma el {_hora(c.get('arreglada'))}; "
                                      f"estaba «{antes.split(' (')[0]}»)")
                hechos.append(f"{ruta.name}: cerrado, volvió a andar")
            continue

        if c.get("estado") != "abierta" or not c.get("para_el_escuadron") or c.get("de_afuera"):
            continue

        if sin_cerrar and not sin_cerrar[1].startswith("publicado"):
            ruta, antes = sin_cerrar
            texto, cambio = _actualizar(ruta.read_text(encoding="utf-8"), c, hoy)
            if cambio:
                ruta.write_text(texto, encoding="utf-8")
                hechos.append(f"{ruta.name}: actualizado ({antes.split(' (')[0] or 'sin estado'})")
            continue

        nuevo = carpeta / f"{hoy.date().isoformat()}-{s}{SUFIJO}.md"
        if sin_cerrar:  # «publicado» y volvió a fallar: el arreglo no alcanzó
            if sin_cerrar[0] == nuevo:
                continue  # el de hoy mismo: no se pisa
            _cambiar_estado(sin_cerrar[0], f"cerrado (el {hoy:%d/%m/%Y} volvió a fallar: sigue en {nuevo.name})")
            hechos.append(f"{sin_cerrar[0].name}: cerrado, volvió a fallar")
        if nuevo.exists():
            continue
        nuevo.write_text(texto_del_pedido(c, hoy, nuevo.name), encoding="utf-8")
        hechos.append(f"{nuevo.name}: nuevo")
    return hechos


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--estado", required=True, help="el JSON de GET /api/v1/soporte/cadenas")
    ap.add_argument("--carpeta", required=True, help="cuaderno/soporte, en la rama del cuaderno")
    ap.add_argument("--ahora", help="ISO 8601 (para las pruebas); por defecto, ahora")
    args = ap.parse_args(argv)

    try:
        estado = json.loads(Path(args.estado).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"No pude leer el estado de la plataforma: {exc}", file=sys.stderr)
        return 2
    if not isinstance(estado, dict) or not isinstance(estado.get("cadenas"), list):
        print("El estado de la plataforma no tiene la forma esperada.", file=sys.stderr)
        return 2
    ahora = datetime.fromisoformat(args.ahora) if args.ahora else datetime.now(timezone.utc)
    hechos = aplicar(estado, Path(args.carpeta), ahora)
    for h in hechos:
        print(h)
    if not hechos:
        print("Nada que cambiar.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
