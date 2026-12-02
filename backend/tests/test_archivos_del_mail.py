"""El bloque de los links del mail de precios sale de links.json (scripts/archivos_del_mail.py).

Son links firmados de cientos de caracteres: uno retipeado o cortado no baja nada
(soporte del scrapeo, 02/12/2026). Links de mentira, sin red.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import archivos_del_mail as am  # noqa: E402


def _url(clave: str, firmado: str, dura: int = 604800) -> str:
    return (f"https://proyecto.supabase.co/storage/v1/s3/precios-semana/2026-12-07/{clave}?X-Amz-Algorithm="
            f"AWS4-HMAC-SHA256&X-Amz-Credential=CLAVEFALSA%2F20261207%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date="
            f"{firmado}&X-Amz-Expires={dura}&X-Amz-SignedHeaders=host&X-Amz-Signature={'f' * 64}")


def _links(tmp_path: Path, archivos: list[dict], cadenas: dict, faltan=()) -> Path:
    (tmp_path / "excel").mkdir(parents=True, exist_ok=True)
    (tmp_path / "excel" / "links.json").write_text(json.dumps(
        {"fecha": "2026-12-07", "vence_en_dias": 7, "archivos": archivos, "cadenas": cadenas, "faltan": list(faltan)},
        ensure_ascii=False), encoding="utf-8")
    return tmp_path


def _carpeta(tmp_path: Path) -> Path:
    devoto = [{"cadena": "Devoto", "archivo": f"Precios Devoto 2026-12-07 (parte {k} de 2).xlsx", "parte": k,
               "partes": 2, "sucursales": suc, "filas": 1000, "mb": 10.0,
               "url": _url(f"Precios%20Devoto%20parte%20{k}.xlsx", "20261207T145000Z")}
              for k, suc in ((1, ["Devoto Carrasco", "Devoto Malvín"]), (2, ["Express Berro", "Portal Américas"]))]
    return _links(tmp_path, devoto + [
        {"cadena": "Ta-Ta", "archivo": "Precios Ta-Ta 2026-12-07.xlsx", "parte": 1, "partes": 1,
         "sucursales": ["Salto"], "filas": 125966, "mb": 5.1, "url": _url("Precios%20Ta-Ta.xlsx", "20261207T144900Z")},
        {"cadena": "FarmaShop", "archivo": "Precios FarmaShop 2026-12-07.xlsx", "parte": 1, "partes": 1,
         "sucursales": ["Web (precio único)"], "filas": 18099, "mb": 0.9,
         "url": _url("Precios%20FarmaShop.xlsx", "20261207T145100Z")},
    ], {"Devoto": {"sucursales": 63, "filas": 2000}, "Ta-Ta": {"sucursales": 15, "filas": 125966},
        "FarmaShop": {"sucursales": 1, "filas": 18099}}, faltan=["Géant"])


def test_cada_link_va_entero_y_una_sola_vez(tmp_path):
    carpeta = _carpeta(tmp_path)
    assert am.main(["--dir", str(carpeta), "--salida", str(tmp_path / "archivos.md")]) == 0
    texto = (tmp_path / "archivos.md").read_text(encoding="utf-8")
    for a in json.loads((carpeta / "excel" / "links.json").read_text(encoding="utf-8"))["archivos"]:
        assert texto.count(a["url"]) == 1
    assert texto.startswith("### 📥 Los archivos\n\n")
    assert "- **Ta-Ta** · 15 sucursales · 125.966 filas: [descargar](" in texto
    assert "- **FarmaShop** · un solo precio para todo el país, el de su web · 18.099 productos: [descargar](" in texto
    assert "**Las demás**, en un archivo cada una:" in texto


def test_el_vencimiento_es_el_de_la_firma_mas_vieja_en_hora_de_montevideo(tmp_path):
    texto, numeros = am.armar(json.loads((_carpeta(tmp_path) / "excel" / "links.json").read_text(encoding="utf-8")))
    # La más vieja es la de Ta-Ta: 07/12 14:49 UTC + 7 días = 14/12 14:49 UTC = 11:49 en Montevideo.
    assert "Los links funcionan hasta el 14/12 a las 11:49." in texto
    assert numeros["vencen"] == "2026-12-14T11:49"


def test_las_partes_dicen_de_que_sucursal_a_cual(tmp_path, capsys):
    carpeta = _carpeta(tmp_path)
    am.main(["--dir", str(carpeta), "--salida", str(tmp_path / "archivos.md")])
    texto = (tmp_path / "archivos.md").read_text(encoding="utf-8")
    assert "**Devoto** · 63 sucursales · 2.000 filas, en 2 partes:" in texto
    assert ": de Devoto Carrasco a Devoto Malvín\n" in texto
    assert ": de Express Berro a Portal Américas" in texto
    assert texto.index("[Parte 1 de 2]") < texto.index("[Parte 2 de 2]") < texto.index("**Las demás**")
    numeros = json.loads(capsys.readouterr().out)
    assert numeros["cadenas"]["Devoto"] == {"filas": 2000, "sucursales": 63, "partes": 2}
    assert numeros["total_filas"] == 2000 + 125966 + 18099 and numeros["faltan"] == ["Géant"]


def test_sin_links_lo_dice_y_sale_con_3(tmp_path, capsys):
    assert am.main(["--dir", str(tmp_path), "--salida", str(tmp_path / "archivos.md")]) == 3
    assert "No hay links" in capsys.readouterr().out
    assert not (tmp_path / "archivos.md").exists()


def test_descargar_todo_va_primero_con_su_aviso(tmp_path, capsys):
    # Lo de main (PR #118): links.json trae el link a /descargas/precios y el aviso del tope de
    # transferencia. Santiago tiene que ver primero ese link, no las partes sueltas.
    carpeta = _carpeta(tmp_path)
    ruta = carpeta / "excel" / "links.json"
    links = json.loads(ruta.read_text(encoding="utf-8"))
    todo = "https://plataforma.example/descargas/precios?m=" + "a%2Fb" * 80
    links["descargar_todo"] = todo
    links["aviso_descargar_todo"] = "Cada «Descargar todo» baja unos 160 MB del Storage de la plataforma."
    ruta.write_text(json.dumps(links, ensure_ascii=False), encoding="utf-8")
    assert am.main(["--dir", str(carpeta), "--salida", str(tmp_path / "archivos.md")]) == 0
    texto = (tmp_path / "archivos.md").read_text(encoding="utf-8")
    assert texto.count(todo) == 1
    assert f"**[⬇️ Descargar todo]({todo})**" in texto
    assert "_Cada «Descargar todo» baja unos 160 MB del Storage de la plataforma._" in texto
    assert texto.index("Descargar todo") < texto.index("[Parte 1 de 2]") < texto.index("**Las demás**")
    assert json.loads(capsys.readouterr().out)["descargar_todo"] is True


def test_sin_descargar_todo_quedan_solo_las_partes(tmp_path):
    texto, numeros = am.armar(json.loads((_carpeta(tmp_path) / "excel" / "links.json").read_text(encoding="utf-8")))
    assert "Descargar todo" not in texto and "Si preferís" not in texto
    assert numeros["descargar_todo"] is False
