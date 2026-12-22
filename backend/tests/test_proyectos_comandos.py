"""Los comandos del cronograma de proyectos para las rutinas y Claude (22/12/2026): `pedidos.py proyectos`,
`cargar-proyectos`, `etapa` y `enganchar` (están en proyectos.py; pedidos.py solo los delega). Sin red: _pedir y
_entrar se reemplazan por una plataforma de mentira que anota lo que se le pidió."""
import argparse
import importlib.util
import json
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPTS = RAIZ / ".claude" / "skills" / "pedidos-de-cambios" / "scripts"


def _cargar(nombre):
    spec = importlib.util.spec_from_file_location(f"{nombre}_de_prueba", SCRIPTS / f"{nombre}.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


proyectos = _cargar("proyectos")

DATOS = {
    "hoy": "2026-12-22",
    "esperando_a_ivan": [{"proyecto": "El Escuadrón como soporte", "etapa": "Pizarra nueva", "tarjeta_id": None,
                          "pr": "https://github.com/IvanCasaviejaTI/marketingTienda/pull/249"},
                         {"proyecto": "Otro", "etapa": "Etapa 2", "tarjeta_id": 31, "pr": None},
                         {"proyecto": "Clientes VIP", "etapa": "Etapa 6", "tarjeta_id": 15, "pr": None, "parte": True}],
    "proyectos": [
        {"clave": "clientes-vip", "titulo": "Clientes VIP", "id": 1,
         "resumen": "Clientes VIP: 4 de 7 etapas publicadas, 63%, la etapa 4 en curso, se estima 23/12.",
         "etapas": [{"id": 11, "clave": "etapa-4", "estado": "en_curso", "nombre_corto": "Etapa 4", "sin_estimar": True},
                    {"id": 12, "clave": "etapa-6", "estado": "en_curso", "desfasada": "publicada"}]},
        {"clave": "escuadron", "titulo": "El Escuadrón", "id": 2, "resumen": "El Escuadrón: …", "etapas": []},
    ],
}


class Plataforma:
    def __init__(self):
        self.pedidos = []
        self.entro = False

    def entrar(self):
        self.entro = True

    def pedir(self, metodo, ruta, cuerpo=None, timeout=120):
        self.pedidos.append((metodo, ruta, cuerpo))
        if metodo == "GET":
            return DATOS
        if ruta.endswith("/cargar"):
            return {"proyectos": [p["clave"] for p in cuerpo["proyectos"]], "en_seco": cuerpo["en_seco"],
                    "cambios": [{"proyecto": "clientes-vip", "etapa": "etapa-4", "campo": "estado",
                                 "antes": "en_fila", "despues": "en_curso"}],
                    "sin_tocar": [{"proyecto": "clientes-vip", "etapa": "etapa-3", "campo": "estado",
                                   "por_que": "lo dicen sus tarjetas (publicada)"}]}
        return {"etapa": {"estado": "en_curso", "porcentaje": 40, "fin_estimado": "2026-12-23",
                          "tarjetas": [{"id": 13}]}}


def _correr(argv, capsys):
    plataforma = Plataforma()
    proyectos.main(argv, plataforma.pedir, plataforma.entrar)
    return plataforma, capsys.readouterr().out


def test_pedidos_delega_los_comandos_del_cronograma():
    """pedidos.py no cambia: los cuatro comandos nuevos van a proyectos.py (así no choca con lo demás)."""
    pedidos = _cargar("pedidos")
    texto = (SCRIPTS / "pedidos.py").read_text(encoding="utf-8")
    assert all(f'"{c}"' in texto for c in proyectos.COMANDOS)
    assert pedidos._cronograma().COMANDOS == proyectos.COMANDOS
    llamados = []

    class Falso:
        COMANDOS = proyectos.COMANDOS

        @staticmethod
        def main(argv, pedir, entrar):
            llamados.append((argv, pedir, entrar))

    pedidos._cronograma = lambda: Falso
    pedidos.main(["proyectos", "--json"])
    assert llamados == [(["proyectos", "--json"], pedidos._pedir, pedidos._entrar)]


def test_proyectos_da_una_linea_por_proyecto_y_lo_que_espera_a_ivan(capsys):
    plataforma, salida = _correr(["proyectos"], capsys)
    assert plataforma.entro and plataforma.pedidos == [("GET", "/escuadron/proyectos", None)]
    renglones = salida.strip().splitlines()
    assert renglones[0] == "Clientes VIP: 4 de 7 etapas publicadas, 63%, la etapa 4 en curso, se estima 23/12."
    assert "Esperando a Ivan:" in renglones
    assert "- El Escuadrón como soporte: Pizarra nueva (https://github.com/IvanCasaviejaTI/marketingTienda/pull/249)" in renglones
    assert "- Otro: Etapa 2 (tarjeta #31)" in renglones
    assert "- Clientes VIP: Etapa 6 (tarjeta #15, una parte)" in renglones
    # Lo que le toca a la rutina: estimar lo abierto sin fecha y mirar lo desfasado.
    assert "- clientes-vip etapa-4: Etapa 4 (en_curso)" in renglones
    assert "- clientes-vip etapa-6: dice en_curso, las tarjetas dicen publicada" in renglones
    assert any(r.startswith("Falta estimar") for r in renglones) and any(r.startswith("Desfasadas") for r in renglones)
    _, salida = _correr(["proyectos", "--json"], capsys)
    assert json.loads(salida)["hoy"] == "2026-12-22"
    assert proyectos.lineas({"proyectos": []}) == ["Todavía no hay proyectos cargados."]


def test_etapa_busca_por_clave_y_manda_solo_lo_que_se_dijo(capsys, tmp_path):
    motivo = tmp_path / "motivo.txt"
    motivo.write_text("Esperamos   la revisión\nde otra área.", encoding="utf-8")
    plataforma, salida = _correr(["etapa", "clientes-vip", "etapa-4", "--estado", "en_curso", "--porcentaje", "40",
                                  "--fin-estimado", "2026-12-23", "--motivo-archivo", str(motivo)], capsys)
    assert plataforma.pedidos[0] == ("GET", "/escuadron/proyectos?archivados=true", None)
    assert plataforma.pedidos[1] == ("PATCH", "/escuadron/proyectos/etapas/11", {
        "estado": "en_curso", "porcentaje": 40, "fin_estimado": "2026-12-23",
        "motivo": "Esperamos la revisión de otra área."})
    assert salida.strip() == "clientes-vip / etapa-4: en_curso, 40%, estimado hasta 2026-12-23, tarjetas #13."
    # A quién espera, también de un archivo.
    espera = tmp_path / "espera.txt"
    espera.write_text("la tabla de equivalencias", encoding="utf-8")
    plataforma, _ = _correr(["etapa", "clientes-vip", "etapa-6", "--estado", "frenada", "--esperando-a-archivo",
                             str(espera)], capsys)
    assert plataforma.pedidos[1][2] == {"estado": "frenada", "esperando_a": "la tabla de equivalencias"}


def test_lo_que_falta_o_esta_mal_frena_antes_de_entrar(capsys, tmp_path):
    for argv in (["etapa", "clientes-vip", "etapa-4"],                       # nada que cambiar
                 ["etapa", "clientes-vip", "etapa-4", "--motivo", "solo"],   # solo el motivo
                 ["etapa", "clientes-vip", "etapa-4", "--porcentaje", "140"],
                 ["etapa", "clientes-vip", "etapa-4", "--pr", "https://otro.sitio/x"]):
        plataforma = Plataforma()
        with pytest.raises(SystemExit):
            proyectos.main(argv, plataforma.pedir, plataforma.entrar)
        assert not plataforma.entro and plataforma.pedidos == []
    # Una fecha mal escrita o una clave con espacios: argparse.
    for argv in (["etapa", "clientes-vip", "etapa-4", "--fin-estimado", "23/12"],
                 ["etapa", "Clientes VIP", "etapa-4", "--porcentaje", "3"]):
        with pytest.raises(SystemExit):
            proyectos.main(argv, Plataforma().pedir, Plataforma().entrar)
    # Una etapa que no existe: dice cuáles hay.
    with pytest.raises(SystemExit, match="tiene: etapa-4, etapa-6"):
        proyectos.main(["etapa", "clientes-vip", "etapa-9", "--porcentaje", "3"], Plataforma().pedir, Plataforma().entrar)
    with pytest.raises(SystemExit, match="hay: clientes-vip, escuadron"):
        proyectos.main(["enganchar", "otro", "etapa-1", "--tarjetas", "1"], Plataforma().pedir, Plataforma().entrar)


def test_enganchar_y_las_tarjetas(capsys):
    assert proyectos.tarjetas("13,19") == [13, 19]
    assert proyectos.tarjetas("#14 #15, #16 14") == [14, 15, 16]
    assert proyectos.tarjetas("") == []
    with pytest.raises(argparse.ArgumentTypeError):
        proyectos.tarjetas("13,abc")
    plataforma, _ = _correr(["enganchar", "clientes-vip", "etapa-6", "--tarjetas", "14,15,16"], capsys)
    assert plataforma.pedidos[1] == ("PUT", "/escuadron/proyectos/etapas/12/tarjetas", {"tarjetas": [14, 15, 16]})


def test_cargar_proyectos_desde_un_archivo(capsys, tmp_path):
    archivo = tmp_path / "proyectos.json"
    archivo.write_text(json.dumps({"origen": "precarga", "proyectos": [
        {"clave": "clientes-vip", "titulo": "Clientes VIP", "etapas": [
            {"clave": "etapa-4", "titulo": "La etapa 4", "estado": "en_curso", "tarjetas": [13]}]}]}), encoding="utf-8")
    plataforma, salida = _correr(["cargar-proyectos", "--archivo", str(archivo), "--en-seco"], capsys)
    metodo, ruta, cuerpo = plataforma.pedidos[0]
    assert (metodo, ruta) == ("POST", "/escuadron/proyectos/cargar")
    assert cuerpo["en_seco"] is True and cuerpo["origen"] == "precarga"
    assert cuerpo["proyectos"][0]["etapas"][0]["tarjetas"] == [13]
    assert salida.splitlines()[0] == "En seco (no se guardó nada): 1 proyectos, 1 cambios."
    assert "- clientes-vip / etapa-4: estado en_fila → en_curso" in salida
    # Lo que la carga no tocó, con el porqué (así se puede correr de nuevo sin error).
    assert "- no se tocó clientes-vip / etapa-3: estado, lo dicen sus tarjetas (publicada)" in salida
    # Un archivo sin la forma: frena antes de entrar.
    malo = tmp_path / "malo.json"
    malo.write_text(json.dumps({"proyectos": [{"clave": "x", "titulo": "X", "etapas": [{"titulo": "sin clave"}]}]}),
                    encoding="utf-8")
    plataforma = Plataforma()
    with pytest.raises(SystemExit, match="lleva clave y título"):
        proyectos.main(["cargar-proyectos", "--archivo", str(malo)], plataforma.pedir, plataforma.entrar)
    assert not plataforma.entro
