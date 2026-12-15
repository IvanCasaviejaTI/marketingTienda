"""Precios y Finanzas los hace Valentina, del Escuadrón Lechuza (15/12/2026).

Ivan: «no quiero solo cambiar nombres, quiero que los agentes hereden y los
viejos se borren». Doña Tina (Precios) y DogTi (Finanzas) ya no están: lo suyo
lo hace Valentina, la economista, con su cara de la oficina. Se lee el código
como texto (sin Node ni build), como test_rrss_pantalla.

Lo que queda con el nombre de antes es historia y está dicho donde se define:
la tabla dona_tina_conversaciones, las claves de ai_usage_logs y el rol «tina»
de los mensajes guardados.

SI UN TEST DE ACÁ FALLA no hay que "arreglar el test": volvió el de antes.
"""
from __future__ import annotations

import pathlib

_RAIZ = pathlib.Path(__file__).resolve().parents[2]
_BACK = _RAIZ / "backend"
_FRONT = _RAIZ / "frontend"

_VIEJOS = (
    _BACK / "app/services/dona_tina_precios.py", _BACK / "app/services/facturacion/dogti_agent.py",
    _BACK / "evals/dogti.py", _FRONT / "components/DonaTinaFloating.tsx", _FRONT / "components/DogTiMascot.tsx",
    _FRONT / "components/DonaTinaTrabajando.tsx", _FRONT / "components/facturacion/DogTiFloating.tsx",
)
_CHATS = (_FRONT / "components/precios/ValentinaEnPrecios.tsx", _FRONT / "components/facturacion/ValentinaEnFinanzas.tsx")
# Lo de Precios y Finanzas, de punta a punta.
_SUYOS = (
    *_CHATS, _FRONT / "components/ValentinaTrabajando.tsx", _FRONT / "components/facturacion/FacturaUploadModal.tsx",
    _FRONT / "app/(dashboard)/facturacion/page.tsx", _FRONT / "app/(dashboard)/precios/page.tsx",
    _FRONT / "app/(dashboard)/precios/listas/page.tsx", _FRONT / "app/(dashboard)/analytics/AnalyticsClient.tsx",
    *sorted((_FRONT / "components/precios").glob("*.tsx")), *sorted((_FRONT / "lib/precios").glob("*.ts")),
    _BACK / "app/services/precios_ia.py", _BACK / "app/services/relacionados.py", _BACK / "app/services/mismo_producto.py",
    _BACK / "app/services/soporte_cadenas.py", _BACK / "app/services/watchlist_service.py",
    *sorted((_BACK / "app/services/facturacion").glob("*.py")), _BACK / "app/api/routes/precios.py",
    _BACK / "app/api/routes/relacionados.py", _BACK / "app/api/routes/facturacion.py", _BACK / "app/models/soporte.py",
    _BACK / "scripts/cruce_masivo.py", _BACK / "scripts/relacionar_todo.py", _BACK / "scripts/pedidos_de_la_plataforma.py",
)


def _texto(ruta: pathlib.Path) -> str:
    return ruta.read_text(encoding="utf-8")


def test_los_de_antes_se_borraron():
    for ruta in _VIEJOS:
        assert not ruta.exists(), f"volvió {ruta.name}"


def test_en_los_chats_esta_valentina_con_su_cara():
    for ruta in _CHATS:
        texto = _texto(ruta)
        assert 'clave="valentina"' in texto and "RetratoPixel" in texto, ruta.name
        assert "RobotMascot" not in texto and "DogTiMascot" not in texto, ruta.name


# Los nombres que vienen de lib/api.ts, que se cambian allá (y entonces acá se sacan).
_DE_LIB_API: tuple[str, ...] = ()   # ya no queda ninguno en lib/api.ts


def test_ni_el_codigo_ni_los_textos_nombran_a_los_de_antes():
    for ruta in _SUYOS:
        texto = _texto(ruta)
        for nombre in _DE_LIB_API:
            texto = texto.replace(nombre, "")
        for viejo in ("Doña Tina", "Dona Tina", "DonaTina", "DogTi", "Dogti", "dona_tina_precios", "dogti_agent"):
            assert viejo not in texto, f"{ruta.name}: {viejo}"
