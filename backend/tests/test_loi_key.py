"""La search key de Algolia de LOi: el formato viejo (input oculto) y el de Next.js
(payload con comillas escapadas, desde ~noviembre de 2026)."""
from app.services.scraper import live_search as ls


def test_formato_viejo():
    html = '<input type="hidden" id="algolia_key" value="0123456789abcdef0123456789abcdef">'
    assert ls._extraer_algolia_key(html) == "0123456789abcdef0123456789abcdef"


def test_formato_next_con_comillas_escapadas():
    html = r'self.__next_f.push([1,"{\"suggest\":{\"appId\":\"90I0MRELM2\",\"searchKey\":\"d85010fc1b48ca21fcbb3bb8d5771014\"}}"])'
    assert ls._extraer_algolia_key(html) == "d85010fc1b48ca21fcbb3bb8d5771014"


def test_json_sin_escapar_y_nada():
    assert ls._extraer_algolia_key('{"searchKey":"d85010fc1b48ca21fcbb3bb8d5771014"}') == "d85010fc1b48ca21fcbb3bb8d5771014"
    assert ls._extraer_algolia_key("sin key") is None
