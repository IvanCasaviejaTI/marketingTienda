#!/usr/bin/env bash
# Los precios de la competencia de la semana: el scrapeo total, cadena por
# cadena, y el Excel liviano para el mail (Ivan, 01/12/2026: el Escuadrón lo
# corre los lunes y se lo manda a pricing).
#
# Lo lanza la rutina «Escuadrón Lechuza: precios de la semana» en segundo
# plano (nohup) y lo va mirando: en la nube, una tarea larga se corta a los 30
# minutos, y el scrapeo entero tarda más. Cada cadena va aparte, con su propio
# tope de tiempo: si una se cuelga o el sitio la bloquea, las demás siguen, y
# el resumen dice cuál faltó.
#
#     bash backend/scripts/precios_de_la_semana.sh /tmp/precios
#
# Al terminar deja LISTO en la carpeta, con el resumen_semana.json, el Excel
# «Precios competencia AAAA-MM-DD (resumen).xlsx», y en excel/ un Excel por
# cadena con una fila por producto y sucursal (indice.json) y, si hay clave
# del Storage, sus links de descarga (links.json).
set -u
DIR="${1:-/tmp/precios}"
# Topes (estimado del 01/12/2026: la corrida entera, 1 a 2 horas). GDU baja
# ~66.000 productos × 72 sucursales (~30 min); FarmaShop tiene páginas de 10
# a 25 s (30 a 75 min); las demás son chicas. Con todos los topes, el peor
# caso es ~4 h 30. TOPE_POR_CADENA pisa todos (para probar).
tope() {
  if [ -n "${TOPE_POR_CADENA:-}" ]; then echo "$TOPE_POR_CADENA"; return; fi
  case "$1" in GDU) echo 60m ;; FarmaShop) echo 90m ;; ElDorado) echo 45m ;; Ta-Ta) echo 30m ;; *) echo 20m ;; esac
}
cd "$(dirname "$0")/.."
mkdir -p "$DIR"
rm -f "$DIR/LISTO"

# Los módulos de la app piden estas variables al importarse (GDU lee la
# cotización del dólar con el servicio de la app). Valores de relleno, como en
# el CI: no se conecta a ninguna base.
export DATABASE_URL="${DATABASE_URL:-postgresql+asyncpg://relleno:relleno@localhost:5432/relleno}"
export APP_SECRET_KEY="${APP_SECRET_KEY:-relleno}"
export ENCRYPTION_KEY="${ENCRYPTION_KEY:-Y2q_vIGd2FgQ4CqY3Fh3du3ZehOWmx4pVHPfpJC44bA=}"

# El Python: 3.11 en un venv propio y con paquetes ya compilados, como la
# noche (README, «Cómo probar»). Con el python3 de la nube, psycopg2-binary
# no compila y pip no instala NADA (pasó en la prueba del 01/12/2026). PYTHON
# pisa todo esto (una PC con su venv).
if [ -n "${PYTHON:-}" ]; then
  PY="$PYTHON"
else
  BASE="$(command -v python3.11 || command -v python3)"
  echo "=== Instalando ($("$BASE" --version 2>&1)) $(date +%H:%M:%S)"
  "$BASE" -m venv "$DIR/venv" && "$DIR/venv/bin/pip" install -q --prefer-binary -r requirements.txt > "$DIR/pip.log" 2>&1 \
    || echo "!!! no se pudieron instalar las dependencias (ver $DIR/pip.log)"
  PY="$DIR/venv/bin/python"
fi

# LIMITE_PAGINAS: para probar rápido (una o dos páginas por cadena).
LIMITE=()
[ -n "${LIMITE_PAGINAS:-}" ] && LIMITE=(--limite-paginas "$LIMITE_PAGINAS")

for cadena in GDU Ta-Ta ElDorado LOi FarmaShop Pigalle BlackDog Electrohogar CoverCompany; do
  echo "=== $cadena $(date +%H:%M:%S) (tope $(tope "$cadena"))"
  timeout "$(tope "$cadena")" "$PY" scripts/scrapeo_total.py --dir "$DIR" --cadenas "$cadena" --sin-excel ${LIMITE[@]+"${LIMITE[@]}"} \
    || echo "!!! $cadena terminó con error o pasó el tope ($(tope "$cadena"))"
done

echo "=== Excel liviano $(date +%H:%M:%S)"
"$PY" scripts/scrapeo_liviano.py --dir "$DIR" > "$DIR/liviano.log" 2>&1 || echo "!!! no se pudo armar el Excel liviano (ver liviano.log)"
# Para pricing (Ivan, 02/12/2026): una fila por producto y sucursal, un Excel por
# cadena (GDU, Ta-Ta, El Dorado, FarmaShop), en partes de menos de 50 MB.
echo "=== Excel por sucursal $(date +%H:%M:%S)"
"$PY" scripts/scrapeo_por_sucursal.py --dir "$DIR" > "$DIR/por_sucursal.log" 2>&1 || echo "!!! no se pudo armar el Excel por sucursal (ver por_sucursal.log)"
# Y se suben al Storage de la plataforma, con un link de 7 días cada uno y el
# de la página «Descargar todo», que junta las partes en el navegador
# (excel/links.json, para el mail). Solo si la rutina pasó la clave S3.
if [ -n "${PRECIOS_S3_KEY_ID:-}" ]; then
  echo "=== Subida al Storage $(date +%H:%M:%S)"
  "$PY" -m pip install -q --prefer-binary boto3 > "$DIR/boto3.log" 2>&1 || echo "!!! no se pudo instalar boto3 (ver boto3.log)"
  "$PY" scripts/subir_precios.py --destino "$DIR/excel" > "$DIR/subir.log" 2>&1 || echo "!!! no se pudieron subir los Excel (ver subir.log)"
fi
date +%H:%M:%S > "$DIR/LISTO"
echo "=== Listo $(cat "$DIR/LISTO")"
