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
    assert numeros["cadenas"]["Devoto"] == {"filas": 2000, "sucursales": 63, "partes": 2, "precio_unico": False}
    assert numeros["cadenas"]["FarmaShop"]["precio_unico"] is True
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


# ── Qué es cada cosa (Ivan, 29/12/2026) ───────────────────────────────────────
# El adjunto: las sucursales de pricing (como siempre). Los links: el scrapeo total, todas las cadenas
# que se bajan desde el servidor y todas sus sucursales. Con las cantidades reales.

ADJUNTO = {"fecha": "07/12/2026", "total_productos": 123456, "solo_pricing": True,
           "sucursales": {"Disco": 3, "Devoto": 14, "Geant": 2, "Ta-Ta": 15, "ElDorado": 17},
           "cadenas": [], "fallaron": []}


def test_el_bloque_dice_que_es_el_adjunto_y_que_son_los_links(tmp_path, capsys):
    carpeta = _carpeta(tmp_path)
    ruta = carpeta / "excel" / "links.json"
    links = json.loads(ruta.read_text(encoding="utf-8"))
    ruta.write_text(json.dumps({**links, "mb_total": 172.4}, ensure_ascii=False), encoding="utf-8")
    (carpeta / "resumen_semana.json").write_text(json.dumps(ADJUNTO), encoding="utf-8")
    assert am.main(["--dir", str(carpeta), "--salida", str(tmp_path / "archivos.md")]) == 0
    texto = (tmp_path / "archivos.md").read_text(encoding="utf-8")
    assert texto.startswith("### 📥 Los archivos\n\n**Qué es cada cosa**\n")
    assert ("- **El adjunto** (el Excel liviano): solo las sucursales de pricing: Disco (3 sucursales), "
            "Devoto (14 sucursales), Géant (2 sucursales), Ta-Ta (15 sucursales) y El Dorado (17 sucursales). "
            "Una fila por producto y cadena: 123.456 filas.") in texto
    assert ("- **Los links** (abajo): el scrapeo total, todas las cadenas que se bajan desde el servidor y todas "
            "sus sucursales: 3 cadenas, 78 sucursales en las 2 que tienen sucursales y 1 con un solo precio para "
            "todo el país; 146.065 filas, una por producto y sucursal (172 MB). No están: Super en Casa (no deja "
            "entrar a servidores de fuera de Uruguay: se baja desde la PC de la oficina) y Electrohogar (no deja "
            "entrar al servidor de la plataforma, le contesta con una verificación anti-robots: se baja desde la PC "
            "de la oficina). Esta semana no llegaron: Géant.") in texto
    # Primero qué es cada cosa, después hasta cuándo andan los links y las partes.
    assert texto.index("Qué es cada cosa") < texto.index("Los links funcionan") < texto.index("[Parte 1 de 2]")
    assert "⚠️" not in texto   # 172 MB: no pasa el tope
    numeros = json.loads(capsys.readouterr().out)
    assert numeros["adjunto"] == {"filas": 123456, "sucursales": ADJUNTO["sucursales"], "solo_pricing": True}
    assert numeros["mb_total"] == 172.4


def test_si_la_semana_pasa_el_tope_el_mail_avisa(tmp_path):
    links = json.loads((_carpeta(tmp_path) / "excel" / "links.json").read_text(encoding="utf-8"))
    aviso = "Aviso para Ivan: los Excel de esta semana pesan 412 MB, más que el tope de 300 MB."
    texto, _ = am.armar({**links, "mb_total": 412.0, "aviso_tope": aviso}, ADJUNTO)
    assert f"⚠️ {aviso}" in texto and texto.index(aviso) < texto.index("Los links funcionan")


def test_sin_el_resumen_del_adjunto_dice_solo_lo_de_los_links(tmp_path):
    links = json.loads((_carpeta(tmp_path) / "excel" / "links.json").read_text(encoding="utf-8"))
    texto, numeros = am.armar(links)
    assert "**El adjunto**" not in texto and "- **Los links** (abajo): el scrapeo total" in texto
    assert "adjunto" not in numeros


# ── El Drive del Escuadrón (29/12/2026) ───────────────────────────────────────
# Con los Excel en el Drive, el mail lleva primero la carpeta de la semana y hasta cuándo queda (12 semanas),
# cada Excel con su link del Drive y sin «Descargar todo» (bajaría del Storage). Sin el Drive, como antes.

def _con_drive(tmp_path: Path) -> dict:
    links = json.loads((_carpeta(tmp_path) / "excel" / "links.json").read_text(encoding="utf-8"))
    for i, a in enumerate(links["archivos"]):
        a["url"] = f"https://drive.google.com/uc?export=download&id=archivo{i}"
    return {**links, "destino": "drive", "vence_en_dias": None, "descargar_todo": None,
            "respaldo": {"descargar_todo": "https://plataforma.example/descargas/precios?m=respaldo"},
            "drive": {"carpeta": "https://drive.google.com/drive/folders/carpeta123", "semanas": 12,
                      "hasta": "2027-03-01", "liviano": "https://drive.google.com/uc?export=download&id=liviano"}}


def test_con_el_drive_el_mail_lleva_la_carpeta_de_la_semana_y_cada_excel_del_drive(tmp_path):
    links = _con_drive(tmp_path)
    texto, numeros = am.armar(links, ADJUNTO)
    carpeta = "**[📁 La carpeta de la semana en Drive](https://drive.google.com/drive/folders/carpeta123)**"
    assert f"{carpeta}: todos los Excel de esta semana y el liviano." in texto
    assert "Quedan en el Drive del Escuadrón 12 semanas, hasta el 01/03/2027." in texto
    for a in links["archivos"]:
        assert texto.count(a["url"]) == 1
    # Primero qué es cada cosa, después la carpeta y recién después cada Excel.
    assert texto.index("Qué es cada cosa") < texto.index(carpeta) < texto.index("Si preferís bajar uno solo:") \
        < texto.index("[Parte 1 de 2]")
    # Ni «Descargar todo» (aunque haya respaldo en el Storage) ni el vencimiento de 7 días del Storage.
    assert "Descargar todo" not in texto and "respaldo" not in texto and "Los links funcionan" not in texto
    assert numeros["drive"] is True and numeros["descargar_todo"] is False and numeros["vencen"] is None


def test_sin_el_drive_el_mail_es_el_de_siempre(tmp_path):
    links = json.loads((_carpeta(tmp_path) / "excel" / "links.json").read_text(encoding="utf-8"))
    texto, numeros = am.armar({**links, "destino": "storage", "drive": None,
                               "drive_error": "ErrorDeDrive: Drive contestó 403 (storageQuotaExceeded)"})
    assert "Drive" not in texto and "Los links funcionan hasta el 14/12 a las 11:49." in texto
    assert numeros["drive"] is False
