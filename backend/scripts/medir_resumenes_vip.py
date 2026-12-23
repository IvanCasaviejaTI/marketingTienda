"""La medición de memoria de la etapa 2 de Clientes VIP en la PC (sección 11.2 del diseño), antes de pedir el
deploy al servidor de pruebas. Solo con una base de PRUEBAS y datos INVENTADOS del tamaño real.

    TEST_DATABASE_URL=postgresql+asyncpg://.../medir_vip python scripts/medir_resumenes_vip.py [--datos carpeta]

Qué hace:
1. Genera datos inventados con la forma exacta del detalle (la de frontend/lib/clientes-vip/resumen.ts y
   detalle.ts) y las cantidades de filas de los archivos reales (solo las cantidades): 2025 (12 meses),
   enero-octubre 2026 y noviembre 2026, más las trampas de siempre (dos cargas viejas «lista» sin detalle y
   una cortada). Con --datos, los guarda ahí y los reusa la próxima vez.
2. Vacía las tablas de Clientes VIP de ESA base y las llena (vip_cargas, vip_detalle, vip_cliente_mes y
   vip_mes_dimension).
3. Corre el trabajo de verdad (`python -m app.jobs.vip_resumenes`, con app/core/aparte.py) en cuatro
   escenarios y mide el proceso cada 20 ms (psutil): la primera vuelta (23 meses), una carga mensual
   (diciembre 2026), «al día» (sin cambios) y fin de 2027 (35 meses, rearmando todo).

Verde si el pico es de 140 MB o menos en los tres primeros, 170 MB o menos en fin de 2027 y la CPU de 30 s o
menos. Antes (prototipo, 20/12/2026): 105 MB de pico y de 13 a 17 s de CPU en la primera vuelta.

Etapa 3 (21/12/2026): vip_cliente_mes lleva también la venta online y la sucursal de cada cliente (inventadas, de
su número y del mes: unos 25 nombres, uno escrito de dos formas), así el perfil y el cubo del filtro general salen
del tamaño real; y al final dice cuánto pesan los cubos (vip_resumen, «cubo:») y los perfiles (vip_cliente_perfil).

Etapa 5 (22/12/2026): producto_mes lleva la columna «margen» (inventada: la venta × una tasa fija por sku) como la
arma el navegador desde la etapa 5 (--sin-margen, como antes), y la base tiene la venta de cada día y de cada día y canal
(inventadas, de la venta de cada mes). Al final dice cuánto pesan los bloques de la etapa 5 y las oportunidades de cada
cliente (vip_cliente_oportunidad).

Etapa 6 (22/12/2026): con --personas, también el sexo y el año de nacimiento (inventados) de cada cliente, así el
perfil y el cubo salen con la tajada por persona (sexo × tramo de edad).

Se niega a correr si la base no es TEST_DATABASE_URL o si es la de backend/.env (la de producción).
"""
from __future__ import annotations

import argparse
import asyncio
import gzip
import json
import os
import sys
import threading
import time
import zlib
from datetime import date
from pathlib import Path

import numpy as np

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

SEMILLA = 20261220
FILAS_POR_PARTE = 150_000
N_CLIENTES = 10_000
CARGAS = {
    3: {"meses": [f"2025-{m:02d}" for m in range(1, 13)],
        "cliente_mes_categoria": 1_143_844, "cliente_subcategoria": 775_080, "producto_mes": 302_026, "productos": 47_733},
    4: {"meses": [f"2026-{m:02d}" for m in range(1, 11)],
        "cliente_mes_categoria": 925_834, "cliente_subcategoria": 714_498, "producto_mes": 247_438, "productos": 44_556},
    5: {"meses": ["2026-11"],
        "cliente_mes_categoria": 87_547, "cliente_subcategoria": 310_857, "producto_mes": 23_176, "productos": 23_176},
}
CATEGORIAS = [
    "ALMACEN", "BEBIDAS", "BEBIDAS CON ALCOHOL", "LACTEOS", "FIAMBRERIA", "CARNICERIA", "ROTISERIA", "PANADERIA",
    "LIMPIEZA", "PERFUMERIA", "FARMACIA", "CONGELADOS", "FRUTAS Y VERDURAS", "MASCOTAS", "BAZAR", "ELECTRO",
    "TEXTIL", "JUGUETERIA", "VINOS", "QUESOS", "PESCADERIA", "DESAYUNO", "GOLOSINAS", "SNACKS", "BEBES",
    "HOGAR", "LIBRERIA", "JARDIN", "FERRETERIA", "DIETETICA", "PASTAS FRESCAS", "HELADOS",
]
SUBS_POR_CATEGORIA = 20
TABLAS = ("cliente_mes_categoria", "cliente_subcategoria", "producto_mes", "productos")
VIP = ("vip_resumen", "vip_resumen_corridas", "vip_detalle", "vip_cliente_mes", "vip_mes_dimension", "vip_clientes",
       "vip_informes", "vip_cargas", "vip_cliente_perfil")
# Las de la etapa 5 (si la base ya tiene la 0130).
VIP_E5 = ("vip_cliente_oportunidad", "vip_dia", "vip_dia_canal")
CON_MARGEN = True
VERDE = {"primera vuelta": 140, "carga mensual": 140, "al día": 140, "fin de 2027": 170}
CPU_MAX = 30


# ---------------------------------------------------------------------------
# Los datos inventados (la forma del navegador; solo las cantidades de filas son las de los archivos reales)
# ---------------------------------------------------------------------------

def _partes(cabecera: str, lineas: list[str]) -> list[bytes]:
    todas = [cabecera] + lineas
    return [gzip.compress(("\n".join(todas[k:k + FILAS_POR_PARTE]) + "\n").encode("utf-8"), 6, mtime=0)
            for k in range(0, len(todas), FILAS_POR_PARTE)]


def generar() -> dict[int, dict[str, list[bytes]]]:
    rng = np.random.default_rng(SEMILLA)
    ids = np.sort(rng.choice(np.arange(1_000_000, 9_999_999), N_CLIENTES, replace=False))
    gasto = rng.lognormal(10.0, 0.6, N_CLIENTES)
    frecuencia = 1 + rng.poisson(5, N_CLIENTES)
    activo = np.clip(rng.beta(18, 1.2, N_CLIENTES), 0.2, 1.0)
    nc = len(CATEGORIAS)
    popular = rng.dirichlet(np.full(nc, 1.2))
    pref = rng.dirichlet(np.full(nc, 0.45), N_CLIENTES) * 0.6 + popular * 0.4
    subs = [(c, f"{CATEGORIAS[c]} SUB{s:02d}") for c in range(nc) for s in range(SUBS_POR_CATEGORIA)]
    sub_cat = np.array([c for c, _ in subs])
    sub_pop = np.concatenate([rng.dirichlet(np.full(SUBS_POR_CATEGORIA, 0.8)) for _ in range(nc)])
    n_skus = 60_000
    sku_sub = rng.integers(0, len(subs), n_skus)
    sku_pop = 1.0 / np.arange(1, n_skus + 1) ** 0.9
    rng.shuffle(sku_pop)
    sku_precio = rng.lognormal(5.0, 0.8, n_skus)
    codigos = np.where(rng.random(n_skus) < 0.8,
                       rng.choice(np.arange(100_000, 9_999_999), n_skus, replace=False).astype(str),
                       np.char.add("773", rng.integers(10**9, 10**10 - 1, n_skus).astype(str)))
    marcas = [f"MARCA{k:04d}" for k in range(3000)]
    sku_marca = rng.integers(0, len(marcas), n_skus)
    sku_mp = rng.random(n_skus) < 0.12
    palabras = [f"PAL{k:03d}" for k in range(400)]
    nombres = [" ".join(palabras[i] for i in rng.integers(0, len(palabras), rng.integers(2, 5)))
               + f" {marcas[sku_marca[k]]} {int(rng.choice([250, 500, 900, 1000, 1500]))}G" for k in range(n_skus)]
    salida = {}
    for carga, cfg in CARGAS.items():
        meses = cfg["meses"]
        nm = len(meses)
        tablas: dict[str, list[bytes]] = {}
        objetivo = cfg["cliente_mes_categoria"]
        por_mes = np.full(nm, objetivo // nm)
        por_mes[: objetivo % nm] += 1
        lineas = []
        for i, mes in enumerate(meses):
            act = np.flatnonzero(rng.random(N_CLIENTES) < activo)
            rng.shuffle(act)
            lam = 1.0
            for _ in range(30):
                q = 1 - np.exp(-lam * pref[act] * nc * 0.55)
                if q.sum() > por_mes[i] * 1.02:
                    break
                lam *= 1.15
            filas, cats = np.nonzero(rng.random(q.shape) < q)
            sobran = len(filas) - por_mes[i]
            if sobran > 0:
                quedan = np.ones(len(filas), bool)
                quedan[rng.choice(len(filas), sobran, replace=False)] = False
                filas, cats = filas[quedan], cats[quedan]
            cli = act[filas]
            venta = np.round(gasto[cli] * pref[cli, cats] * rng.lognormal(0, 0.5, len(cli)) * 1.6).astype(np.int64)
            neg = rng.random(len(cli)) < 0.003
            venta[neg] = -np.abs(venta[neg]) // 10
            unid = np.round(np.abs(venta) / rng.lognormal(5.0, 0.5, len(cli)), 2)
            tk = np.maximum(1, rng.binomial(frecuencia[cli], np.clip(pref[cli, cats] * 4, 0.05, 1.0)))
            for a, c, v, un, t in zip(ids[cli].tolist(), cats.tolist(), venta.tolist(), unid.tolist(), tk.tolist()):
                lineas.append(f"{a};{mes};{CATEGORIAS[c]};{v};{un:g};{t}")
        tablas["cliente_mes_categoria"] = _partes("id_cliente;mes;categoria;venta;unidades;tickets", lineas)
        objetivo = cfg["cliente_subcategoria"]
        peso = activo * (0.5 + rng.random(N_CLIENTES))
        n_por_cliente = np.minimum(rng.multinomial(objetivo, peso / peso.sum()), len(subs) - 5)
        falta = objetivo - n_por_cliente.sum()
        if falta:
            n_por_cliente[np.argsort(n_por_cliente)[:falta]] += 1
        lineas = []
        p_sub = pref[:, sub_cat] * sub_pop[None, :]
        for c in rng.permutation(N_CLIENTES):
            n = int(n_por_cliente[c])
            if n <= 0:
                continue
            w = p_sub[c] / p_sub[c].sum()
            elegidas = rng.choice(len(subs), n, replace=False, p=w)
            k_meses = 1 + rng.binomial(nm - 1, np.clip(w[elegidas] * 60, 0.05, 0.95))
            for s, k in zip(elegidas.tolist(), k_meses.tolist()):
                lista = "|".join(meses[j] for j in sorted(rng.choice(nm, k, replace=False).tolist()))
                v = int(gasto[c] * w[s] * k * rng.lognormal(0, 0.6) * 0.9)
                lineas.append(f"{ids[c]};{CATEGORIAS[subs[s][0]]};{subs[s][1]};{lista};{v};"
                              f"{round(abs(v) / float(rng.lognormal(5.0, 0.5)), 2):g}")
        tablas["cliente_subcategoria"] = _partes("id_cliente;categoria;subcategoria;meses;venta;unidades", lineas)
        n_cat = cfg["productos"]
        catalogo = rng.choice(n_skus, n_cat, replace=False, p=sku_pop ** 0.5 / (sku_pop ** 0.5).sum())
        objetivo = cfg["producto_mes"]
        por_mes = np.full(nm, objetivo // nm)
        por_mes[: objetivo % nm] += 1
        en_mes = [set() for _ in range(nm)]
        for s in catalogo.tolist():
            libres = [j for j in range(nm) if len(en_mes[j]) < por_mes[j]]
            en_mes[int(rng.choice(libres))].add(s)
        wcat = sku_pop[catalogo] ** 0.7
        wcat = wcat / wcat.sum()
        for j in range(nm):
            falta = por_mes[j] - len(en_mes[j])
            if falta > 0:
                for s in rng.choice(catalogo, min(len(catalogo), falta * 3), replace=False, p=wcat).tolist():
                    if len(en_mes[j]) >= por_mes[j]:
                        break
                    en_mes[j].add(s)
        lineas = []
        for j, mes in enumerate(meses):
            skus = np.array(sorted(en_mes[j]))
            rng.shuffle(skus)
            v = np.round(sku_pop[skus] * 4e6 * rng.lognormal(0, 0.7, len(skus)) + sku_precio[skus]).astype(np.int64)
            un = np.round(v / sku_precio[skus], 2)
            tk = np.maximum(1, (un / rng.uniform(1.0, 2.5, len(skus))).astype(np.int64))
            for s, vv, uu, tt in zip(skus.tolist(), v.tolist(), un.tolist(), tk.tolist()):
                lineas.append(f"{codigos[s]};{mes};{vv};{uu:g};{tt}")
        tablas["producto_mes"] = _partes("sku;mes;venta;unidades;tickets", lineas)
        lineas = []
        orden = catalogo.copy()
        rng.shuffle(orden)
        for s in orden.tolist():
            c, sub = subs[sku_sub[s]]
            mp = "Sin dato" if carga == 5 else ("Marca propia" if sku_mp[s] else "Otras marcas")
            lineas.append(f"{codigos[s]};{nombres[s]};{CATEGORIAS[c]};{sub};{marcas[sku_marca[s]]};{mp}")
        tablas["productos"] = _partes("sku;producto;categoria;subcategoria;marca;marca_propia", lineas)
        salida[carga] = tablas
        print(f"  carga {carga} generada", flush=True)
    return salida


def datos(carpeta: Path | None) -> dict[int, dict[str, list[bytes]]]:
    """Los datos inventados: de `carpeta` si ya están (un .csv.gz de varios miembros por tabla), si no se generan."""
    if carpeta and all((carpeta / f"carga{c}" / f"{t}.csv.gz").exists() for c in CARGAS for t in TABLAS):
        salida = {}
        for c in CARGAS:
            salida[c] = {}
            for t in TABLAS:
                crudo, partes = (carpeta / f"carga{c}" / f"{t}.csv.gz").read_bytes(), []
                while crudo:
                    d = zlib.decompressobj(wbits=31)
                    d.decompress(crudo)
                    usado = len(crudo) - len(d.unused_data)
                    partes.append(crudo[:usado])
                    crudo = d.unused_data
                salida[c][t] = partes
        print(f"datos inventados de {carpeta}", flush=True)
        return salida
    print("generando datos inventados del tamaño real (un par de minutos)…", flush=True)
    salida = generar()
    if carpeta:
        for c, tablas in salida.items():
            (carpeta / f"carga{c}").mkdir(parents=True, exist_ok=True)
            for t, partes in tablas.items():
                (carpeta / f"carga{c}" / f"{t}.csv.gz").write_bytes(b"".join(partes))
    return salida


# ---------------------------------------------------------------------------
# La base de pruebas
# ---------------------------------------------------------------------------

def _url_segura() -> str:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url:
        sys.exit("Falta TEST_DATABASE_URL (una base de PRUEBAS, migrada).")
    env = BACKEND / ".env"
    if env.exists():
        for linea in env.read_text(encoding="utf-8", errors="replace").splitlines():
            if linea.strip().startswith("DATABASE_URL="):
                prod = linea.split("=", 1)[1].strip().strip('"').strip("'")
                if prod and prod.replace("+asyncpg", "") == url.replace("+asyncpg", ""):
                    sys.exit("TEST_DATABASE_URL es la base de backend/.env (producción): no se mide ahí.")
    return url


def _fecha(m: str) -> date:
    return date(int(m[:4]), int(m[5:7]), 1)


def _cambiar_mes(gz: bytes, de: str, a: str) -> bytes:
    return gzip.compress(gzip.decompress(gz).replace(f";{de};".encode(), f";{a};".encode()), 6, mtime=0)


def _con_margen(gz: bytes, parte: int) -> bytes:
    """Una parte de producto_mes con la columna «margen» al final (etapa 5): la venta × una tasa fija por sku (de 10% a
    35%, inventada)."""
    if not CON_MARGEN:
        return gz
    lineas = gzip.decompress(gz).decode().split("\n")
    salida = []
    for k, linea in enumerate(lineas):
        if not linea:
            salida.append(linea)
            continue
        if parte == 0 and k == 0:
            salida.append(linea + ";margen")
            continue
        sku, _mes, venta, _u, _t = linea.split(";")
        tasa = 0.10 + (zlib.crc32(sku.encode()) % 26) / 100
        salida.append(f"{linea};{round(int(venta) * tasa)}")
    return gzip.compress("\n".join(salida).encode(), 6, mtime=0)


async def _hay_tabla(conn, tabla: str) -> bool:
    return bool(await conn.fetchval("SELECT to_regclass($1) IS NOT NULL", tabla))


async def _dias(conn, totales: dict[str, tuple[int, int]]) -> None:
    """vip_dia y vip_dia_canal (etapa 5) de cada mes: la venta del mes repartida en sus días con un patrón fijo por día
    de la semana (inventado) y, cada día, en los 4 canales."""
    import calendar
    from datetime import timedelta

    if not await _hay_tabla(conn, "vip_dia_canal"):
        return
    peso_dia = (1.0, 0.95, 0.97, 1.0, 1.15, 1.35, 0.8)
    canales = (("Tienda Inglesa", 0.70), ("E-commerce", 0.25), ("Smart", 0.04), ("Sin clasificar", 0.01))
    dias, por_canal = [], []
    for mes, (venta, tickets) in totales.items():
        d0 = _fecha(mes)
        n = calendar.monthrange(d0.year, d0.month)[1]
        fechas = [d0 + timedelta(days=k) for k in range(n)]
        pesos = [peso_dia[f.weekday()] for f in fechas]
        suma = sum(pesos)
        for f, w in zip(fechas, pesos):
            v, tk = round(venta * w / suma), max(1, round(tickets * w / suma))
            dias.append((f, v, v // 4, tk, max(1, tk * 3 // 4)))
            for c, parte in canales:
                por_canal.append((f, c, round(v * parte), round(v * parte) // 4, max(1, round(tk * parte))))
    fechas_meses = [_fecha(m) for m in totales]
    for tabla in ("vip_dia", "vip_dia_canal"):
        await conn.execute(f"DELETE FROM {tabla} WHERE date_trunc('month', fecha)::date = ANY($1::date[])", fechas_meses)
    await conn.copy_records_to_table("vip_dia", records=dias, columns=["fecha", "venta", "margen", "tickets", "clientes"])
    await conn.copy_records_to_table("vip_dia_canal", records=por_canal,
                                     columns=["fecha", "canal", "venta", "margen", "tickets"])


async def _vaciar(conn) -> None:
    tablas = list(VIP) + [t for t in VIP_E5 if await _hay_tabla(conn, t)]
    await conn.execute("TRUNCATE " + ", ".join(tablas) + " RESTART IDENTITY CASCADE")


async def _llenar(conn, d: dict) -> None:
    await _vaciar(conn)
    if d.get("personas") is not None:
        await conn.execute("TRUNCATE vip_cliente_persona")
        await conn.copy_records_to_table("vip_cliente_persona", records=d["personas"], columns=[
            "id_cliente", "sexo", "anio_nacimiento", "fuente_sexo", "fuente_anio"])
    cargas = [(1, "VIP 2025.xlsx", CARGAS[3]["meses"], "lista"), (2, "VIP ene-oct 2026.xlsx", CARGAS[4]["meses"], "lista"),
              (3, "VIP 2025 (de nuevo).xlsx", CARGAS[3]["meses"], "lista"),
              (4, "VIP ene-oct 2026 (de nuevo).xlsx", CARGAS[4]["meses"], "lista"),
              (5, "VIP noviembre 2026.xlsx", CARGAS[5]["meses"], "lista"),
              (6, "VIP noviembre 2026 (se cortó).xlsx", CARGAS[5]["meses"], "cargando")]
    for i, a, m, e in cargas:
        await conn.execute("INSERT INTO vip_cargas (id, archivo, meses, estado) VALUES ($1, $2, $3::json, $4)",
                           i, a, json.dumps(m), e)
    await conn.execute("SELECT setval(pg_get_serial_sequence('vip_cargas', 'id'), 6)")
    for c in (3, 4, 5):
        for t in TABLAS:
            for parte, gz in enumerate(d[c][t]):
                if t == "producto_mes":
                    gz = _con_margen(gz, parte)
                filas = gzip.decompress(gz).count(b"\n") - (1 if parte == 0 else 0)
                await conn.execute("INSERT INTO vip_detalle (carga_id, nombre, parte, filas, datos) VALUES ($1,$2,$3,$4,$5)",
                                   c, t, parte, filas, gz)
    await conn.execute("INSERT INTO vip_detalle (carga_id, nombre, parte, filas, datos) VALUES (6, $1, 0, 1, $2)",
                       "cliente_mes_categoria", d[5]["cliente_mes_categoria"][0])
    await _cliente_mes(conn, {c: d[c]["cliente_mes_categoria"] for c in (3, 4, 5)})


def _sucursal(cliente: int, mes: str) -> str | None:
    """La sucursal donde más compró (inventada): unas 25, una escrita de dos formas según el año, y algunos sin."""
    k = cliente % 29
    if k == 28:
        return None
    if k == 4:
        return "ATLANTICO" if mes < "2026-01" else "Atlántico"
    return f"SUCURSAL {k:02d}" if (cliente // 29 + int(mes[5:])) % 11 else f"SUCURSAL {(k + 1) % 25:02d}"


def _online(cliente: int, venta: int) -> int:
    """La venta online (inventada): uno de cada seis compra casi todo online; otros, una parte."""
    return int(venta * (0.8 if cliente % 6 == 0 else 0.3 if cliente % 6 == 1 else 0.02))


async def _cliente_mes(conn, por_carga: dict[int, list[bytes]], cambio: tuple[str, str] | None = None) -> None:
    """vip_cliente_mes y vip_mes_dimension: las sumas por cliente y mes, y por mes y categoría, del detalle."""
    venta: dict[tuple[int, str], list[int]] = {}
    dim: dict[tuple[str, str], int] = {}
    for c, partes in por_carga.items():
        for parte, gz in enumerate(partes):
            texto = gzip.decompress(gz).decode()
            for linea in texto.split("\n")[1 if parte == 0 else 0:]:
                if not linea:
                    continue
                idc, mes, cat, v, _u, tk = linea.split(";")
                if cambio:
                    mes = cambio[1]
                x = venta.setdefault((int(idc), mes), [0, 0, c])
                x[0] += int(v)
                x[1] += int(tk)
                dim[(mes, cat)] = dim.get((mes, cat), 0) + int(v)
    filas = [(i, _fecha(m), v, v // 4, 1, t, min(28, max(1, t // 2)), _online(i, v), 0, 0, _sucursal(i, m), None, c)
             for (i, m), (v, t, c) in venta.items()]
    totales: dict[str, list[int]] = {}
    for (_i, m), (v, t, _c) in venta.items():
        x = totales.setdefault(m, [0, 0])
        x[0] += v
        x[1] += t
    await _dias(conn, {m: (v, t) for m, (v, t) in totales.items()})
    await conn.copy_records_to_table("vip_cliente_mes", records=filas, columns=[
        "id_cliente", "mes", "venta", "margen", "unidades", "tickets", "dias", "venta_ecommerce", "venta_smart",
        "venta_marca_propia", "sucursal", "categorias", "carga_id"])
    await conn.copy_records_to_table("vip_mes_dimension", records=[
        (_fecha(m), "categoria", cat, v, 0, 0, 0, 0) for (m, cat), v in dim.items()],
        columns=["mes", "dimension", "valor", "venta", "margen", "unidades", "tickets", "clientes"])


async def _sumar_mes(conn, d: dict, mes: str) -> None:
    """Una carga mensual más: la de noviembre 2026 con el mes cambiado (como hace la carga de cada mes)."""
    carga = await conn.fetchval("INSERT INTO vip_cargas (archivo, meses, estado) VALUES ($1, $2::json, 'lista') "
                                "RETURNING id", f"VIP {mes}.xlsx", json.dumps([mes]))
    for t in TABLAS:
        for parte, gz in enumerate(d[5][t]):
            nuevo = gz if t == "productos" else _cambiar_mes(gz, "2026-11", mes)
            if t == "producto_mes":
                nuevo = _con_margen(nuevo, parte)
            filas = gzip.decompress(nuevo).count(b"\n") - (1 if parte == 0 else 0)
            await conn.execute("INSERT INTO vip_detalle (carga_id, nombre, parte, filas, datos) VALUES ($1,$2,$3,$4,$5)",
                               carga, t, parte, filas, nuevo)
    await _cliente_mes(conn, {carga: d[5]["cliente_mes_categoria"]}, cambio=("2026-11", mes))


# ---------------------------------------------------------------------------
# Medir
# ---------------------------------------------------------------------------

class Vigia:
    """La memoria de los procesos hijos (el trabajo), cada 20 ms."""

    def __init__(self):
        import psutil
        self.psutil = psutil
        self.yo = psutil.Process()
        self.pico = 0.0
        self.corriendo = True
        self.hilo = threading.Thread(target=self._mirar, daemon=True)

    def _mirar(self):
        while self.corriendo:
            total = 0.0
            try:
                for h in self.yo.children(recursive=True):
                    try:
                        mi = h.memory_info()
                        total += max(mi.rss, getattr(mi, "peak_wset", 0)) / 2**20
                    except (self.psutil.NoSuchProcess, self.psutil.AccessDenied):
                        pass
            except self.psutil.NoSuchProcess:
                pass
            self.pico = max(self.pico, total)
            time.sleep(0.02)

    def __enter__(self):
        self.hilo.start()
        return self

    def __exit__(self, *_):
        self.corriendo = False
        self.hilo.join()


def _personas(d: dict) -> list[tuple]:
    """El sexo y el año de nacimiento (inventados, con semilla) de los clientes del detalle: 8% sin sexo, 10% sin año
    y unos pocos con una fecha rara."""
    ids = set()
    for c in (4, 5):
        for gz in d[c]["cliente_mes_categoria"]:
            for linea in gzip.decompress(gz).decode().split(chr(10)):
                if linea and linea[0].isdigit():
                    ids.add(int(linea.split(";", 1)[0]))
    rng = np.random.default_rng(SEMILLA + 6)
    filas = []
    for i in sorted(ids):
        sexo = None if rng.random() < 0.08 else int(rng.choice([1, 2, 3], p=[0.55, 0.43, 0.02]))
        anio = None if rng.random() < 0.10 else int(rng.integers(1935, 2005)) if rng.random() > 0.005 else 2018
        if sexo or anio:
            filas.append((i, sexo, anio, "a" if sexo else None, "a" if anio else None))
    return filas


async def _correr(url: str, forzar: bool) -> dict:
    from app.core import aparte
    from app.services.vip_resumenes import servicio

    entrada = {"corrida": None, "forzar": forzar, "tope_mb": 400, "base_tope_mb": 0, "excluidos": []}
    with Vigia() as v:
        r = await aparte.correr("medición", servicio.MODULO, entrada, env={**servicio.ENV, "DATABASE_URL": url})
    res = r["resultado"] or {}
    return {"ok": r["ok"], "codigo": r["codigo"], "pico_mb": round(v.pico, 1), "pico_propio_mb": res.get("pico_mb"),
            "cpu_s": res.get("cpu_s"), "segundos": r["segundos"], "resultado": res.get("resultado"),
            "meses": len(res.get("meses") or []), "bytes": res.get("bytes"), "bytes_cubos": res.get("bytes_cubos"),
            "bytes_perfiles": res.get("bytes_perfiles"), "bytes_oportunidades": res.get("bytes_oportunidades"),
            "fases": res.get("fases")}


async def main(args) -> int:
    import asyncpg

    url = _url_segura()
    d = datos(Path(args.datos) if args.datos else None)
    if args.personas:
        d = {**d, "personas": _personas(d)}
    url_pg = url.replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(url_pg, statement_cache_size=0)
    resultados = {}
    try:
        print("llenando la base de pruebas…", flush=True)
        await _llenar(conn, d)
        print("1/4 primera vuelta (23 meses)…", flush=True)
        resultados["primera vuelta"] = await _correr(url, False)
        await _sumar_mes(conn, d, "2026-12")
        print("2/4 carga mensual (diciembre 2026)…", flush=True)
        resultados["carga mensual"] = await _correr(url, False)
        print("3/4 al día…", flush=True)
        resultados["al día"] = await _correr(url, False)
        if not args.sin_2027:
            for m in range(1, 12):
                await _sumar_mes(conn, d, f"2027-{m:02d}")
            print("4/4 fin de 2027 (35 meses, rearmando todo)…", flush=True)
            resultados["fin de 2027"] = await _correr(url, True)
        tam = await conn.fetchval("SELECT pg_total_relation_size('vip_resumen')")
        cubos = await conn.fetchval("SELECT coalesce(sum(length(datos)), 0) FROM vip_resumen WHERE bloque = 'cubo'")
        perfiles = await conn.fetchval("SELECT coalesce(sum(length(datos)), 0) FROM vip_cliente_perfil")
        n_perfiles = await conn.fetchval("SELECT count(*) FROM vip_cliente_perfil")
        tam_perfiles = await conn.fetchval("SELECT pg_total_relation_size('vip_cliente_perfil')")
        e5 = {r["bloque"]: int(r["b"]) for r in await conn.fetch(
            "SELECT bloque, sum(length(datos)) AS b FROM vip_resumen WHERE bloque IN ('estados', 'dias', 'margen', "
            "'oportunidades') GROUP BY bloque")}
        if await _hay_tabla(conn, "vip_cliente_oportunidad"):
            e5["vip_cliente_oportunidad"] = int(await conn.fetchval(
                "SELECT coalesce(sum(length(datos)), 0) FROM vip_cliente_oportunidad"))
            e5["vip_cliente_oportunidad_tabla"] = int(await conn.fetchval(
                "SELECT pg_total_relation_size('vip_cliente_oportunidad')"))
    finally:
        if not args.dejar:
            await _vaciar(conn)
        await conn.close()
    verde = True
    print("\nescenario         pico MB  (tope)  CPU s  pared s  meses  resultado")
    for nombre, r in resultados.items():
        ok = r["ok"] and r["pico_mb"] <= VERDE[nombre] and (r["cpu_s"] or 0) <= CPU_MAX
        verde &= ok
        print(f"{nombre:16} {r['pico_mb']:8.1f}  ({VERDE[nombre]})  {r['cpu_s'] or 0:5.1f}  {r['segundos']:7}  "
              f"{r['meses']:5}  {r['resultado']}  {'VERDE' if ok else 'ROJO'}")
    print(f"\nvip_resumen: {tam / 2**20:.1f} MB (antes de compactar). Prototipo: 105 MB y 13 a 17 s de CPU.")
    print(f"etapa 3: cubos {cubos / 2**20:.2f} MB (en vip_resumen), perfiles {perfiles / 2**20:.2f} MB en {n_perfiles} "
          f"meses (vip_cliente_perfil: {tam_perfiles / 2**20:.2f} MB con la tabla)")
    if e5:
        print("etapa 5: " + ", ".join(f"{k} {v / 2**20:.2f} MB" for k, v in sorted(e5.items())))
    print("RESULTADO:", "VERDE" if verde else "ROJO")
    if args.salida:
        Path(args.salida).write_text(json.dumps({"resultados": resultados, "vip_resumen_bytes": tam, "verde": verde,
                                                 "cubos_bytes": cubos, "perfiles_bytes": perfiles,
                                                 "perfiles_tabla_bytes": tam_perfiles, "meses_con_perfil": n_perfiles,
                                                "etapa5_bytes": e5, "con_margen": CON_MARGEN},
                                                ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if verde else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--datos", help="carpeta para guardar (y reusar) los datos inventados")
    p.add_argument("--salida", help="un JSON con los resultados")
    p.add_argument("--sin-2027", action="store_true", help="sin el escenario de fin de 2027")
    p.add_argument("--dejar", action="store_true", help="no vaciar las tablas al terminar")
    p.add_argument("--sin-margen", action="store_true", help="producto_mes sin la columna «margen» (como antes)")
    p.add_argument("--personas", action="store_true", help="con sexo y año de nacimiento inventados (etapa 6)")
    a = p.parse_args()
    CON_MARGEN = not a.sin_margen
    sys.exit(asyncio.run(main(a)))
