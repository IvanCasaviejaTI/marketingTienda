"""La historia en el Drive del Escuadrón (app/services/historia.py, etapa 2a, 31/12/2026): las ventanas, el índice en
las propiedades de cada archivo, armar y comprobar el archivo de un mes, leer con memoria y sin fallar si el Drive no
contesta, y lo que juntan las pantallas (historia_lectores, aviso_de_precios). Todo sin red ni base: el Drive de
mentira del almacén (EnMemoria) y la API de Drive en memoria (test_almacen_drive.DriveConAlmacen). Lo que necesita
Postgres (mover de verdad) está en test_historia_con_base.py."""
from __future__ import annotations

import asyncio
import gzip
import json
import time
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.services import almacen, aviso_de_precios, historia, historia_lectores as hl

UTC = timezone.utc


@pytest.fixture(autouse=True)
def _limpio():
    historia.olvidar()
    yield
    historia.olvidar()


@pytest.fixture
def drive():
    donde = almacen.EnMemoria()
    almacen.usar(donde)
    return donde


def _gz(filas: list[dict]) -> bytes:
    return gzip.compress(b"".join(json.dumps(f, separators=(",", ":")).encode() + b"\n" for f in filas), mtime=0)


def _subir(alm: almacen.Almacen, corto: str, mes: str, filas: list[dict], version: int = 1, ok: bool = True,
           pk: str = "id", fecha: str = "created_at") -> historia.Archivo:
    """Un archivo de la historia como lo deja mover_mes (sin la base)."""
    h = historia.POR_NOMBRE[corto]
    armador = historia.Armador(h)
    armador.nuevas([(f[pk], f[fecha], json.dumps(f, separators=(",", ":"))) for f in filas])
    e = armador.cerrar()
    ref = alm.subir_con_propiedades(historia.clave_del_archivo(h, mes, version), e.datos, historia.TIPO,
                                    historia.propiedades(h, mes, version, e))
    if ok:
        alm.marcar(ref.id, {"ok": "1"})
    return historia.indice_de(alm.listar_por("historia", corto)).get(mes)


# ---------------------------------------------------------------------------
# Las ventanas y los meses (puras)
# ---------------------------------------------------------------------------

def test_el_corte_es_la_medianoche_de_montevideo_de_hace_la_ventana():
    ahora = datetime(2026, 12, 31, 2, 0, tzinfo=UTC)          # 30/12 a las 23:00 en Montevideo
    h = historia.POR_NOMBRE["notificaciones"]
    c = historia.corte(h, ahora, env={})
    assert c == datetime(2026, 12, 16, 3, 0, tzinfo=UTC)      # 16/12 00:00 en Montevideo: 14 días antes del 30/12
    assert historia.corte(h, ahora, env={"HISTORIA_DIAS_NOTIFICACIONES": "21"}) == datetime(2026, 12, 9, 3, tzinfo=UTC)
    assert historia.corte(h, ahora, env={"HISTORIA_DIAS_NOTIFICACIONES": "0"}) is None   # apagada
    assert historia.corte(h, ahora, env={"HISTORIA_DIAS_NOTIFICACIONES": "x"}) == c      # lo raro: la de siempre


def test_las_ventanas_cubren_a_quien_lee_cada_tabla():
    v = {h.corto: h.dias for h in historia.HISTORIAS}
    assert v["notificaciones"] == 14
    assert v["precios"] == 84                    # las 12 semanas del plan
    assert v["uso_de_ia"] > 90                   # el resumen del Escuadrón mira hasta 90 días; la pantalla, hasta 90
    assert v["auditoria"] > 90
    for h in historia.HISTORIAS:
        assert h.tabla and h.se_mueve and h.quien_lee
        assert not almacen.AREA_PROHIBIDA.search(h.area)


def test_lo_de_clientes_vip_nunca_se_mueve_y_los_avisos_que_se_buscan_sin_fecha_tampoco():
    assert historia.PROHIBIDA in historia.POR_NOMBRE["uso_de_ia"].se_mueve
    aud = historia.POR_NOMBRE["auditoria"].se_mueve
    for accion in ("user.login", "escuadron.correo.enviado", "escuadron.decision.por_correo",
                   "escuadron.pizarra.pr_reemplazado"):
        assert f"'{accion}'" in aud
    assert historia.PROHIBIDA in aud
    notif = historia.POR_NOMBRE["notificaciones"].se_mueve
    assert "precio_sube" in notif and "mail_pendiente IS FALSE" in notif
    # Las constantes de los que buscan sin fecha son las mismas que acá.
    from app.services import decision_por_correo, escuadron_pizarra
    assert decision_por_correo.CORREO_ENVIADO in aud and decision_por_correo.ACCION in aud
    assert escuadron_pizarra.PR_REEMPLAZADO in aud
    from app.services.avisos_por_mail import TIPOS_PRECIOS
    assert all(t in notif for t in TIPOS_PRECIOS)


def test_meses_y_limites_en_hora_de_montevideo():
    assert historia.mes_de(datetime(2026, 12, 1, 2, 0, tzinfo=UTC)) == "2026-11"   # 30/11 23:00 en Montevideo
    ini, fin = historia.limites_del_mes("2026-12")
    assert ini == datetime(2026, 12, 1, 3, tzinfo=UTC) and fin == datetime(2027, 1, 1, 3, tzinfo=UTC)
    assert historia.meses_entre(datetime(2026, 10, 20, tzinfo=UTC), datetime(2027, 1, 2, 12, tzinfo=UTC)) == [
        "2026-10", "2026-11", "2026-12", "2027-01"]
    assert historia.meses_entre(ini, ini) == []


def test_la_pasada_es_cada_noche_a_las_tres_y_media():
    antes = datetime(2026, 12, 31, 5, 0, tzinfo=UTC)          # 2:00 en Montevideo
    assert historia.proxima_vez(antes, False) == datetime(2026, 12, 31, 6, 30, tzinfo=UTC)
    despues = datetime(2026, 12, 31, 12, 0, tzinfo=UTC)
    assert historia.proxima_vez(despues, True) == datetime(2027, 1, 1, 6, 30, tzinfo=UTC)
    assert historia.proxima_vez(despues, False) == despues


def test_el_aviso_dice_desde_cuando_en_hora_de_montevideo():
    assert "no está disponible ahora" in historia.aviso()
    assert "16/12/2026" in historia.aviso(datetime(2026, 12, 16, 3, tzinfo=UTC))


# ---------------------------------------------------------------------------
# El índice y el archivo de un mes (puras)
# ---------------------------------------------------------------------------

def test_el_indice_toma_la_ultima_version_comprobada_y_lo_viejo_sobra():
    def f(id_, mes, version, ok, creado="2026-12-31T00:00:00Z"):
        return {"id": id_, "n": 10, "creado": creado,
                "props": {"mes": mes, "version": str(version), "sha256": "a" * 64, "ok": "1" if ok else "0"}}
    archivos = [f("a", "2026-11", 1, True), f("b", "2026-11", 2, True), f("c", "2026-11", 3, False),
                f("d", "2026-12", 1, True), {"id": "x", "n": 1, "props": {}}]
    ind = historia.indice_de(archivos)
    assert {m: a.id for m, a in ind.items()} == {"2026-11": "b", "2026-12": "d"}
    ahora = datetime(2026, 12, 31, 0, 30, tzinfo=UTC)
    assert {a.id for a in historia.sobrantes(archivos, ahora)} == {"a"}       # la sin ok es de recién: espera
    assert {a.id for a in historia.sobrantes(archivos, ahora + timedelta(hours=2))} == {"a", "c"}


def test_el_archivo_junta_lo_nuevo_con_lo_anterior_sin_repetir_y_vale_lo_de_la_base():
    h = historia.POR_NOMBRE["notificaciones"]
    viejo = [{"id": 1, "user_id": 5, "leida": False, "created_at": "2026-11-02T10:00:00+00:00"},
             {"id": 2, "user_id": 5, "leida": False, "created_at": "2026-11-03T10:00:00+00:00"}]
    a = historia.Armador(h)
    a.nuevas([(2, datetime(2026, 11, 3, 10, tzinfo=UTC), json.dumps({"id": 2, "user_id": 5, "leida": True,
                                                                     "created_at": "2026-11-03T10:00:00+00:00"})),
              (3, datetime(2026, 11, 20, 10, tzinfo=UTC), json.dumps({"id": 3, "user_id": 6, "leida": True,
                                                                      "created_at": "2026-11-20T10:00:00+00:00"}))])
    assert a.anteriores(_gz(viejo)) == 1
    e = a.cerrar()
    filas = historia.sacar(e.datos)
    assert sorted((f["id"], f["leida"]) for f in filas) == [(1, False), (2, True), (3, True)]
    assert e.filas == 3 and e.ids == [2, 3]
    assert (e.id_min, e.id_max) == (1, 3)
    assert e.desde == datetime(2026, 11, 2, 10, tzinfo=UTC) and e.hasta == datetime(2026, 11, 20, 10, tzinfo=UTC)
    historia.comprobar(e.datos, h, 3, [2, 3])
    with pytest.raises(ValueError, match="filas"):
        historia.comprobar(e.datos, h, 4, [2, 3])
    with pytest.raises(ValueError, match="faltan"):
        historia.comprobar(e.datos, h, 3, [2, 3, 99])


def test_las_propiedades_y_la_clave_entran_en_lo_que_acepta_drive():
    for h in historia.HISTORIAS:
        e = historia.Escrito(b"x", 1_234_567, [], datetime(2026, 11, 1, 3, 0, 0, 123456, tzinfo=UTC),
                             datetime(2026, 12, 1, 2, 59, 59, 999999, tzinfo=UTC),
                             2_000_000_000 if h.pk_numero else None, 2_100_000_000 if h.pk_numero else None)
        clave = historia.clave_del_archivo(h, "2026-11", 123)
        props = historia.propiedades(h, "2026-11", 123, e)
        assert clave.startswith(h.area + "/2026-11/v123-") and clave.endswith(".jsonl.gz")
        assert len(clave.encode()) <= almacen.TOPE_CLAVE
        almacen.propiedades_del_archivo(clave, almacen.ORIGEN_FIJO, {**props, "ok": "1"})   # no tira


def test_sacar_filtra_antes_de_leer_cada_linea():
    datos = _gz([{"id": 1, "user_id": 5}, {"id": 2, "user_id": 50}, {"id": 3, "user_id": 5}])
    assert [f["id"] for f in historia.sacar(datos, filtro=b'"user_id":5,')] == []      # la última clave no lleva coma
    assert [f["id"] for f in historia.sacar(datos, filtro=b'"user_id":5}')] == [1, 3]
    assert historia.sacar(datos, elegir=lambda f: f["id"] > 1, convertir=lambda f: f["id"]) == [2, 3]


def test_elegir_archivos_por_mes_por_fechas_y_por_numeros():
    def a(mes, id_min, id_max):
        return historia.Archivo("i" + mes, "", mes, 1, 1, 1, "a" * 64, None, None, id_min, id_max, True, "")
    ind = {m: a(m, lo, hi) for m, lo, hi in (("2026-10", 1, 100), ("2026-11", 101, 200), ("2026-12", 201, 300))}
    assert [x.mes for x in historia.elegir_archivos(ind, meses=["2026-11"])] == ["2026-11"]
    assert [x.mes for x in historia.elegir_archivos(ind, desde=datetime(2026, 11, 15, tzinfo=UTC),
                                                     hasta=datetime(2026, 12, 2, tzinfo=UTC))] == ["2026-11", "2026-12"]
    assert [x.mes for x in historia.elegir_archivos(ind, ids=(150, 210))] == ["2026-11", "2026-12"]
    assert historia.elegir_archivos(ind, ids=(301, 400)) == []


# ---------------------------------------------------------------------------
# El almacén: propiedades, índice y que el barrido de huérfanos no los vea
# ---------------------------------------------------------------------------

def test_la_historia_son_archivos_fijos_que_el_barrido_de_huerfanos_no_ve(drive):
    alm = almacen.almacen()
    _subir(alm, "uso_de_ia", "2026-08", [{"id": 1, "created_at": "2026-08-02T10:00:00+00:00"}])
    otro = almacen.referencia_de(alm.guardar(almacen.FACTURACION, "f.pdf", b"%PDF-1.4 x"))
    assert [f["id"] for f in drive.todos()] == [otro.id]
    [f] = drive.listar_por("historia", "uso_de_ia")
    assert f["props"]["origen"] == almacen.ORIGEN_FIJO and f["props"]["ok"] == "1"
    assert f["props"]["tabla"] == "ai_usage_logs" and f["props"]["mes"] == "2026-08"
    drive.marcar(f["id"], {"ok": None})
    assert "ok" not in drive.listar_por("historia", "uso_de_ia")[0]["props"]


def test_las_propiedades_no_pisan_la_clave_ni_el_origen_y_avisan_si_no_entran():
    p = almacen.propiedades_del_archivo("Historia/Salud/2026-11/v1-x.gz", almacen.ORIGEN_FIJO,
                                        {"clave": "otra", "origen": "core-tienda", "mes": "2026-11"})
    assert p == {"clave": "Historia/Salud/2026-11/v1-x.gz", "origen": almacen.ORIGEN_FIJO, "mes": "2026-11"}
    with pytest.raises(ValueError, match="no entra"):
        almacen.propiedades_del_archivo("c", extra={"largo": "x" * 200})


def test_en_drive_lista_por_propiedad_y_marca_sin_tocar_las_demas():
    from test_almacen_drive import DriveConAlmacen, _en_drive
    import re as _re

    class ConPropiedades(DriveConAlmacen):
        """Lo que DriveConAlmacen no hace: PATCH que junta propiedades y listar con appProperties."""

        def request(self, method, url, params=None, json=None, data=None, headers=None, timeout=None):
            params = params or {}
            de = almacen.drive_modulo()
            ruta = url.removeprefix(de.API + "/")
            m = _re.fullmatch(r"files/([^/]+)", ruta)
            if m and method == "PATCH":
                self.pedidos.append((method, url))
                for k, v in json["appProperties"].items():
                    if v is None:
                        self.propiedades[m[1]].pop(k, None)
                    else:
                        self.propiedades[m[1]][k] = v
                return _ok(m[1])
            r = super().request(method, url, params=params, json=json, data=data, headers=headers, timeout=timeout)
            if ruta == "files" and method == "GET" and "appProperties" in params.get("fields", ""):
                for f in r.json()["files"]:
                    f["appProperties"] = dict(self.propiedades.get(f["id"], {}))
            return r

    from drive_falso import Respuesta

    def _ok(id_):
        return Respuesta(200, {"id": id_})

    api = ConPropiedades()
    a = _en_drive(api)
    ref = a.subir_con_propiedades("Historia/Auditoría/2026-05/v1-auditoria-2026-05.jsonl.gz", b"\x1f\x8b datos",
                                  historia.TIPO, {"historia": "auditoria", "mes": "2026-05", "sha256": "b" * 64})
    assert api.propiedades[ref.id]["origen"] == almacen.ORIGEN_FIJO
    a.marcar(ref.id, {"ok": "1"})
    [f] = a.listar_por("historia", "auditoria")
    assert f["id"] == ref.id and f["props"]["ok"] == "1" and f["props"]["mes"] == "2026-05"
    assert f["props"]["clave"] == ref.clave
    assert a.donde.todos() == []                       # el barrido mira solo ORIGEN


# ---------------------------------------------------------------------------
# Leer: memoria, Drive caído, índice viejo
# ---------------------------------------------------------------------------

def test_leer_baja_una_vez_y_despues_sale_de_la_memoria(drive):
    alm = almacen.almacen()
    _subir(alm, "uso_de_ia", "2026-08", [{"id": i, "feature": "x", "created_at": "2026-08-02T10:00:00+00:00"}
                                         for i in range(1, 6)])
    alm.memoria.olvidar()
    lectura = asyncio.run(historia.leer("uso_de_ia", meses=["2026-08"], convertir=lambda f: f["id"]))
    assert lectura.completa and lectura.filas == [1, 2, 3, 4, 5]
    pedidos = len(drive.pedidos)
    otra = asyncio.run(historia.leer("uso_de_ia", meses=["2026-08"], convertir=lambda f: f["id"]))
    assert otra.filas == [1, 2, 3, 4, 5] and len(drive.pedidos) == pedidos, "ni el índice ni el archivo se piden de nuevo"


def test_si_el_drive_no_contesta_devuelve_nada_y_el_aviso(drive):
    alm = almacen.almacen()
    _subir(alm, "auditoria", "2026-05", [{"id": 1, "created_at": "2026-05-20T10:00:00+00:00"}])
    historia.olvidar()
    drive.falla = ConnectionError("sin red")
    lectura = asyncio.run(historia.leer("auditoria", aviso_desde=datetime(2026, 7, 1, 3, tzinfo=UTC)))
    assert lectura.filas == [] and not lectura.completa and "01/07/2026" in lectura.aviso


def test_sin_drive_en_el_proceso_leer_dice_que_no_esta_disponible():
    almacen.usar(None)
    lectura = asyncio.run(historia.leer("auditoria"))
    assert lectura.filas == [] and lectura.aviso


def test_si_otro_proceso_escribio_una_version_nueva_lee_esa(drive):
    alm = almacen.almacen()
    v1 = _subir(alm, "salud", "2026-08", [{"id": "a", "created_at": "2026-08-02T10:00:00+00:00"}], pk="id")
    assert historia.indice_sincronico(alm, "salud")["2026-08"].id == v1.id      # queda en memoria
    _subir(alm, "salud", "2026-08", [{"id": "a", "created_at": "2026-08-02T10:00:00+00:00"},
                                     {"id": "b", "created_at": "2026-08-03T10:00:00+00:00"}], version=2)
    alm.borrar(v1.referencia())
    lectura = asyncio.run(historia.leer("salud", convertir=lambda f: f["id"]))
    assert lectura.completa and lectura.filas == ["a", "b"]


def test_lo_que_queda_en_memoria_tiene_tope(monkeypatch):
    monkeypatch.setattr(historia, "CACHE_FILAS", 10)
    historia._a_lo_leido(("a", "x"), list(range(6)))
    historia._a_lo_leido(("b", "x"), list(range(6)))
    assert historia._de_lo_leido(("a", "x")) is None and historia._de_lo_leido(("b", "x")) == list(range(6))
    historia._a_lo_leido(("c", "x"), list(range(11)))                 # más que el tope: no se guarda
    assert historia._de_lo_leido(("c", "x")) is None


# ---------------------------------------------------------------------------
# Lo que juntan las pantallas (puras)
# ---------------------------------------------------------------------------

def test_el_aviso_de_precios_junta_los_dos_lados_y_vale_lo_de_la_base():
    t = lambda d: datetime(2026, 11, d, 12, tzinfo=UTC)  # noqa: E731
    drive_ = [(10, 7, "precio_sube", t(1)), (11, 8, "precio_baja", t(1)), (12, 7, "precio_baja", t(2)),
              (99, 9, "precio_sube", t(3))]
    base = [(12, 7, "precio_sube", t(2)), (13, 8, "precio_sube", t(3))]
    filas = aviso_de_precios.juntar_filas(drive_, base, 10, 13)
    assert sorted(filas) == [10, 11, 12, 13] and filas[12][2] == "precio_sube"
    assert aviso_de_precios.ultima_de_cada_producto(filas) == {7: ("precio_sube", t(2)), 8: ("precio_sube", t(3))}


def test_el_uso_de_ia_del_drive_se_suma_al_de_la_base():
    t = datetime(2026, 8, 3, 15, tzinfo=UTC)
    filas = [hl.Uso(1, 5, "don_tino_precios", "anthropic", "claude", 100, 20, 0.5, t),
             hl.Uso(2, 6, "voz", "azure", "tts", 9999, 0, 0.25, t),
             hl.Uso(3, 5, "don_tino_precios", "anthropic", "claude", 10, 2, 0.25, t + timedelta(days=1))]
    drive_ = hl.sumar_uso(filas)
    assert drive_["entrada"] == 110 and drive_["salida"] == 22          # la voz no suma tokens
    def base():
        return {"total_cost_usd": 1.0, "total_input_tokens": 1000, "total_output_tokens": 100,
                "by_provider": [{"provider": "anthropic", "cost_usd": 1.0}],
                "by_feature": [{"feature": "don_tino_precios", "cost_usd": 1.0}],
                "by_user": [{"user_id": u, "user_email": None, "cost_usd": 0.01 * u} for u in range(20, 32)],
                "daily": [{"date": "2026-10-01", "cost_usd": 1.0}]}
    r = hl.mezclar_uso(base(), drive_)
    assert r["total_cost_usd"] == pytest.approx(2.0)
    assert {p["provider"]: p["cost_usd"] for p in r["by_provider"]} == {"anthropic": 1.75, "azure": 0.25}
    assert [d["date"] for d in r["daily"]] == ["2026-08-03", "2026-08-04", "2026-10-01"]
    assert len(r["by_user"]) == 10 and r["by_user"][0]["user_id"] == 5          # 0,75: el que más gastó
    solo_base = hl.mezclar_uso(base(), None)
    assert len(solo_base["by_user"]) == 10 and solo_base["by_user"][0]["user_id"] == 31


def test_el_uso_de_ia_va_al_drive_solo_si_el_periodo_empieza_antes_del_corte():
    ahora = datetime(2026, 12, 31, 15, tzinfo=UTC)
    c = historia.corte(historia.POR_NOMBRE["uso_de_ia"], ahora)
    assert hl.uso_necesita_drive(c.date(), ahora) and hl.uso_necesita_drive(date(2026, 1, 1), ahora)
    assert not hl.uso_necesita_drive(date(2026, 12, 1), ahora)       # los 90 días de la pantalla no llegan


def test_la_auditoria_sigue_en_el_drive_en_el_mismo_orden():
    t = lambda d: datetime(2026, 5, d, 12, tzinfo=UTC)  # noqa: E731
    recientes = [{"id": 100, "created_at": t(30)}]
    viejas_base = [{"id": 5, "created_at": t(10)}]                      # un ingreso viejo que se queda
    drive_ = [{"id": 4, "created_at": t(9)}, {"id": 6, "created_at": t(11)}, {"id": 5, "created_at": t(10)}]
    pagina = hl.pagina_mezclada(recientes, viejas_base, drive_, cuantas_recientes=1, offset=0, limit=3)
    assert [e["id"] for e in pagina] == [100, 6, 5]
    siguiente = hl.pagina_mezclada([], viejas_base, drive_, cuantas_recientes=1, offset=3, limit=3)
    assert [e["id"] for e in siguiente] == [4]


def test_los_cambios_del_mes_como_los_cuenta_la_base():
    t = lambda m, d: datetime(2026, m, d, 12, tzinfo=UTC)  # noqa: E731
    P = hl.Precio
    filas = [P(1, 7, 100.0, "$", None, t(9, 20)),      # el de antes, del mes anterior
             P(2, 7, 110.0, "$", None, t(10, 2)),      # sube 10 %
             P(3, 7, 110.0, "$", None, t(10, 5)),      # igual: no es cambio
             P(4, 7, 99.0, "$", None, t(10, 9)),       # baja
             P(5, 8, 3.0, "U$S", "s1", t(10, 3)),      # sin precio de antes: no cuenta
             P(6, 8, 121.0, "$", "s1", t(10, 4)),      # cambió la moneda: no cuenta
             P(7, 7, 50.0, "$", None, t(11, 1)),       # del mes siguiente: no
             P(2, 7, 110.0, "$", None, t(10, 2))]      # repetida (los dos lados): una vez
    cambios = hl.cambios_del_mes(filas, date(2026, 10, 1))
    assert [(c.item, c.precio, c.antes) for c in sorted(cambios, key=lambda c: c.cuando)] == [
        (7, 110.0, 100.0), (7, 99.0, 110.0)]
    info = {7: SimpleNamespace(watchlist_id=1, tienda="Disco", ti_sku="123", nombre="Leche", con_relacion=True)}
    [fila] = hl.por_dia(cambios[:1], info)
    assert fila[1:7] == (1, "Disco", "123", "Leche", 1, 0) and fila[7] == pytest.approx(0.1)
    assert hl.por_sku(cambios, info) == [("123", 1, 1)]


def test_el_mes_va_al_drive_solo_si_empieza_antes_del_corte():
    ahora = datetime(2026, 12, 31, 15, tzinfo=UTC)
    assert hl.precios_necesita_drive(date(2026, 9, 1), ahora)
    assert hl.precios_necesita_drive(date(2026, 10, 1), ahora)        # el corte es el 08/10: parte en el Drive
    assert not hl.precios_necesita_drive(date(2026, 11, 1), ahora)


def test_las_filas_del_excel_salen_como_las_escribe_la_base():
    cuando = datetime(2026, 9, 1, 12, 30, tzinfo=UTC)
    assert hl.fila_del_excel("Leche", "Disco", 489.0, "$", cuando) == (
        '{"producto":"Leche","tienda":"Disco","precio":489,"moneda":"$","checked_at":"2026-09-01T12:30:00+00:00"}')
    assert '"precio":48.5' in hl.fila_del_excel("x", None, 48.5, "$", cuando.replace(microsecond=120))
    assert '"checked_at":"2026-09-01T12:30:00.000120+00:00"' in hl.fila_del_excel("x", None, 1, "$",
                                                                                   cuando.replace(microsecond=120))
    filas = [("B", "x", 1, "$", cuando, 2), ("A", "x", 1, "$", cuando + timedelta(days=1), 3),
             ("A", "x", 1, "$", cuando, 9)]
    assert [f[5] for f in hl.ordenar_historial(filas)] == [9, 3, 2]


def test_sin_drive_en_el_proceso_las_pantallas_hacen_lo_de_siempre():
    almacen.usar(None)
    assert asyncio.run(hl.uso_del_drive(None, date(2020, 1, 1), date(2026, 12, 31), None)) == (None, None)
    assert asyncio.run(hl.cambios_de_precio(None, [1], date(2020, 1, 1), "dia")) == (None, None)
    assert asyncio.run(hl.historial_con_el_drive(None, SimpleNamespace(id=1, created_at=None))) == (None, None)


# ---------------------------------------------------------------------------
# Medir: leer un mes del Drive con 150 ms por pedido (sin red)
# ---------------------------------------------------------------------------

def test_leer_un_mes_con_el_drive_lento_tarda_unos_pedidos_y_despues_nada():
    donde = almacen.EnMemoria()
    alm = almacen.usar(donde)
    filas = [{"id": i, "user_id": 5 + i % 10, "tipo": "precio_sube", "mensaje": "Leche Conaprole 1 L en Disco: "
              "$ 56 → $ 59 (+5 %)", "leida": True, "watchlist_item_id": 1000 + i % 3000,
              "created_at": "2026-11-02T10:00:00+00:00"} for i in range(1, 20_001)]
    _subir(alm, "notificaciones", "2026-11", filas)
    alm.memoria.olvidar()
    historia.olvidar()
    donde.demora = 0.15
    donde.pedidos.clear()
    empezo = time.perf_counter()
    lectura = asyncio.run(historia.leer("notificaciones", ids=(1, 20_000), clave="avisos-de-precio:5",
                                        filtro=b'"user_id":5,', convertir=lambda f: f["id"]))
    frio = time.perf_counter() - empezo
    empezo = time.perf_counter()
    asyncio.run(historia.leer("notificaciones", ids=(1, 20_000), clave="avisos-de-precio:5",
                              filtro=b'"user_id":5,', convertir=lambda f: f["id"]))
    tibio = time.perf_counter() - empezo
    assert len(lectura.filas) == 2_000
    assert donde.pedidos.count("listar") == 1 and donde.pedidos.count("bajar") == 1
    assert frio < 2.0 and tibio < 0.05
