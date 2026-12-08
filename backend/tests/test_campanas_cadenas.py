"""Campañas de la competencia: las 22 cadenas se cargan solas, un sitio que nos bloquea (FarmaShop
desde la nube, HTTP 403) no se sigue pidiendo, y todos los sitios de las cadenas están en la lista
de dominios que el dueño tiene que habilitar en la nube (skill campanas-competencia). Sin red."""
import importlib.util
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

import pytest

CAMPANAS = Path(__file__).resolve().parents[1] / "scripts" / "campanas"
SKILL = Path(__file__).resolve().parents[2] / ".claude" / "skills" / "campanas-competencia" / "SKILL.md"
sys.path.insert(0, str(CAMPANAS))
import campanas_del_dia as cd  # noqa: E402

EXTRA = ["AMV", "Botiga", "Cover Company", "DIMM", "Divino", "El Clon", "Electrohogar", "Estación Hogar", "Fama",
         "FarmaShop", "Farmacity", "LOi", "Mosca", "Pigalle", "San Roque", "Stienda", "Zona Tecno"]


@pytest.fixture
def modulos():
    """Carga los módulos de cadenas/ como lo hace el programa, y deja sys.path y sys.modules como estaban
    (los módulos se agregan su carpeta al path: fama, loi... no tienen que quedar sueltos)."""
    path, mods = list(sys.path), set(sys.modules)
    sys.modules.setdefault("campanas_del_dia", cd)
    cargados = []
    for f in cd.modulos_de_cadenas():
        spec = importlib.util.spec_from_file_location(f"cadena_{f.stem}", f)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        cargados.append(mod)
    yield cargados
    sys.path[:] = path
    for k in set(sys.modules) - mods:
        del sys.modules[k]


def test_se_cargan_las_17_cadenas_de_la_carpeta_y_con_las_5_grandes_son_22(modulos):
    nombres = [m.CADENA for m in modulos]
    assert sorted(nombres) == sorted(EXTRA)
    assert len(set(nombres) | set(cd.ORDEN_CADENAS)) == 22
    for m in modulos:
        assert callable(m.recolectar), m.CADENA
        assert urlparse(m.BASE).scheme == "https" and urlparse(m.BASE).netloc, m.CADENA
    # los ayudantes y probar.py no son cadenas
    assert not any(f.name.startswith("_") or f.name == "probar.py" for f in cd.modulos_de_cadenas())


class _Respuesta:
    def __init__(self, codigo):
        self.status_code = codigo


class _Sesion:
    def __init__(self, codigos):
        self.codigos, self.pedidos = codigos, []
        self.headers = {}

    def request(self, metodo, url, timeout=None, **kw):
        self.pedidos.append(url)
        return _Respuesta(self.codigos(url))


def test_un_sitio_que_nos_bloquea_no_se_sigue_pidiendo():
    web = cd.Web(pausa=0)
    web.s = _Sesion(lambda url: 403 if "farmashop" in url else 200)
    for ruta in ("robots.txt", "", "bases-y-condiciones", "otra"):
        assert web.get(f"https://tienda.farmashop.com.uy/{ruta}") is None
    assert web.get("https://www.disco.com.uy/") is not None
    assert web.s.pedidos == ["https://tienda.farmashop.com.uy/robots.txt", "https://tienda.farmashop.com.uy/",
                             "https://www.disco.com.uy/"]
    assert web.estado_sitio("tienda.farmashop.com.uy") == (cd.NO_SE_PUDO, "HTTP 403")
    assert web.estado_sitio("www.disco.com.uy") == ("ok", "")
    assert web.estado_sitio("loi.com.uy") == ("ok", "")  # no se le pidió nada: no se sabe que esté mal
    assert any("no nos deja entrar (HTTP 403)" in x for x in web.log)


def test_un_403_suelto_en_un_sitio_que_anda_no_lo_bloquea():
    web = cd.Web(pausa=0)
    web.s = _Sesion(lambda url: 403 if url.endswith("/categoria") else 200)
    assert web.get("https://electrohogar.uy/") is not None
    for _ in range(3):
        assert web.get("https://electrohogar.uy/categoria") is None
    assert web.get("https://electrohogar.uy/otra") is not None
    assert web.estado_sitio("electrohogar.uy") == ("ok", "")


def _dominios_de_la_skill() -> set[str]:
    texto = SKILL.read_text(encoding="utf-8")
    bloque = texto.split("## Los dominios de la nube", 1)[1].split("\n## ", 1)[0]
    return set(re.findall(r"`([a-z0-9.-]+\.[a-z]{2,})`", bloque))


def test_los_sitios_de_las_cadenas_y_los_bancos_estan_en_la_lista_de_dominios(modulos):
    dominios = _dominios_de_la_skill()
    sitios = {urlparse(m.BASE).netloc for m in modulos} | set(cd.SITIO.values())
    fuentes = set(re.findall(r"https://([a-z0-9.-]+)", CAMPANAS.joinpath("campanas_del_dia.py").read_text(encoding="utf-8")))
    for m in modulos:
        fuentes |= set(re.findall(r"https://([a-z0-9.-]+)", Path(m.__file__).read_text(encoding="utf-8")))
    for f in CAMPANAS.joinpath("cadenas").glob("_*.py"):
        fuentes |= set(re.findall(r"https://([a-z0-9.-]+)", f.read_text(encoding="utf-8")))
    fuentes -= {"issuu.com"}  # El Clon: solo se arma el link al folleto, no se pide
    faltan = sorted((sitios | fuentes) - dominios)
    assert faltan == [], f"faltan en la skill: {faltan}"
