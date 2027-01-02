"""Config mínima para que los módulos de la app se puedan importar en los
tests sin una base ni secretos reales.

Settings() se instancia al importar app.core.config, así que las env vars
tienen que existir ANTES de cualquier import de la app — por eso van acá, en
conftest, que pytest ejecuta primero. Son los mismos dummies que usa el CI
para el chequeo de imports (ver .github/workflows/ci.yml).

Casi todos los tests son puros: no tocan la base ni la red. Los que necesitan
Postgres (test_tablero_agencia_api.py, test_agencia_externa_api.py) usan la
base de TEST_DATABASE_URL, en la última migración, y corren adentro de una
transacción que se deshace; sin esa variable se saltean. Desde el 16/11/2026
el CI levanta una base vacía, la migra y los corre (ver
.github/workflows/ci.yml): antes se salteaban siempre, y lo que cuidan —quién
ve qué en el tablero y en el calendario— quedaba sin protección. Nunca contra
producción.
"""
import os
import sys
import pathlib

os.environ.setdefault("APP_SECRET_KEY", "test-dummy-secret")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test_dummy")
os.environ.setdefault("ENCRYPTION_KEY", "Y2q_vIGd2FgQ4CqY3Fh3du3ZehOWmx4pVHPfpJC44bA=")
# La etapa 2 de Clientes VIP no se arma sola después de cada carga en las pruebas (lanzaría un proceso aparte
# en medio de las de la etapa 1): las suyas la prenden a mano (tests/test_vip_resumenes_trabajo.py).
os.environ.setdefault("VIP_RESUMENES_AUTO", "false")
# Lo mismo con las acciones de Clientes VIP (etapa 4): no se miden solas después de cada carga (abrirían otra conexión
# a la base); las suyas las prenden a mano (tests/test_vip_acciones_rutas.py).
os.environ.setdefault("VIP_ACCIONES_AUTO", "false")

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _cotizaciones_sin_internet(monkeypatch, tmp_path):
    """Las cotizaciones de los sitios (scraper/cotizaciones.py) nunca salen a
    internet en las pruebas: sin cotización, salvo que la prueba ponga una
    (monkeypatch de LECTORES). Cada prueba con su propio archivo."""
    from app.services.scraper import cotizaciones

    def sin_red():
        raise RuntimeError("sin internet en las pruebas")

    monkeypatch.setattr(cotizaciones, "LECTORES", {s: sin_red for s in cotizaciones.LECTORES})
    monkeypatch.setattr(cotizaciones, "_DIR", tmp_path / "cotizaciones")
    cotizaciones.olvidar()
    yield
    cotizaciones.olvidar()


@pytest.fixture(autouse=True)
def _escuadron_sin_red(monkeypatch):
    """La oficina del Escuadrón nunca sale a internet ni a la base en las
    pruebas (14/12/2026): el marcador de la noche no se puede leer (vale lo de
    siempre), lo que cuenta el servidor por Valentina (las corridas de las
    campañas y de los precios) se anota en una lista, y la biblioteca no se
    pone al día sola. Devuelve esa lista (ver el fixture `en_la_oficina`)."""
    import math

    from app.services import escuadron, escuadron_archivo

    async def sin_red(*_a, **_k):
        raise RuntimeError("sin internet en las pruebas")

    contado: list[dict] = []

    async def anotar(agente, estado, que_hace="", minutos=60, **extra):
        contado.append({"agente": agente, "estado": estado, "que_hace": que_hace, "minutos": minutos, **extra})
        return True

    async def sin_ponerse_al_dia(forzar=False):
        return False

    monkeypatch.setattr(escuadron, "_bajar_marcador", sin_red)
    monkeypatch.setattr(escuadron, "_marcador", {"cuando": -math.inf, "fecha": None, "noche": None})
    monkeypatch.setattr(escuadron, "contar_desde_el_servidor", anotar)
    monkeypatch.setattr(escuadron_archivo, "ponerse_al_dia", sin_ponerse_al_dia)
    monkeypatch.setattr(escuadron_archivo, "_estado", {"ultima": -math.inf, "al_dia": None})
    yield contado


@pytest.fixture(autouse=True)
def _imagenes_del_correo_sin_red(monkeypatch):
    """Las imágenes de los mails del Escuadrón (31/12/2026) nunca se bajan de internet en las pruebas: la bajada
    falla y la imagen queda como link. Las pruebas que las meten en el mail ponen su propia bajada."""
    from app.services import imagenes_del_correo

    async def sin_red(*_a, **_k):
        raise imagenes_del_correo.NoSeBaja("sin internet en las pruebas")

    monkeypatch.setattr(imagenes_del_correo, "_bajar", sin_red)
    imagenes_del_correo.olvidar()      # lo guardado de una prueba no pasa a la siguiente
    yield
    imagenes_del_correo.olvidar()


@pytest.fixture
def en_la_oficina(_escuadron_sin_red):
    """Lo que el servidor contó en la oficina del Escuadrón durante la prueba."""
    return _escuadron_sin_red


@pytest.fixture(autouse=True)
def _archivos_sin_drive():
    """Ninguna prueba sube ni baja del Drive de verdad (app/services/almacen.py, 31/12/2026): sin almacén, los
    archivos quedan en la base como siempre. Las del almacén ponen el suyo de mentira (almacen.usar)."""
    from app.services import almacen

    almacen.usar(None)
    yield
    almacen.olvidar()


@pytest.fixture(autouse=True)
def _memoria_de_los_agentes_de_cero():
    """La memoria de los agentes vive en el Drive desde el 01/01/2027 (app/services/memoria_agentes.py): lo que una
    prueba dejó en memoria no pasa a la siguiente. Las que la prueban ponen la API de Drive falsa."""
    from app.services import agentes, memoria_agentes

    memoria_agentes.olvidar()
    agentes.olvidar()
    yield
    memoria_agentes.olvidar()
    agentes.olvidar()


@pytest.fixture(autouse=True)
def _baldes_sin_drive():
    """Lo mismo para los baldes del Storage que pasaron al Drive (scripts/almacen_drive.py, etapa 3): ninguna prueba
    usa el Drive de verdad aunque la PC tenga el permiso en las variables de entorno. Las que lo prueban ponen su
    balde de mentira (almacen_drive.usar) y prenden el Drive a mano."""
    scripts = str(pathlib.Path(__file__).resolve().parent.parent / "scripts")
    if scripts not in sys.path:
        sys.path.append(scripts)
    import almacen_drive

    almacen_drive.olvidar()
    almacen_drive.sin_drive(True)
    yield
    almacen_drive.olvidar()
    almacen_drive.sin_drive(True)
