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
# Al terminar deja LISTO en la carpeta, con el resumen_semana.json y el Excel
# «Precios competencia AAAA-MM-DD (resumen).xlsx».
set -u
DIR="${1:-/tmp/precios}"
# Topes (estimado del 01/12/2026: la corrida entera, 1 a 2 horas). GDU baja
# ~66.000 productos × 72 sucursales (~30 min); FarmaShop tiene páginas de 10
# a 25 s (30 a 75 min); las demás son chicas. Con todos los topes, el peor
# caso es ~4 h 30. TOPE_POR_CADENA pisa todos (para probar).
tope() {
  if [ -n "${TOPE_POR_CADENA:-}" ]; then echo "$TOPE_POR_CADENA"; return; fi
  case "$1" in GDU) echo 60m ;; FarmaShop) echo 90m ;; *) echo 20m ;; esac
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

PY="${PYTHON:-python3}"
for cadena in GDU Ta-Ta ElDorado LOi FarmaShop Pigalle BlackDog Electrohogar CoverCompany; do
  echo "=== $cadena $(date +%H:%M:%S) (tope $(tope "$cadena"))"
  timeout "$(tope "$cadena")" "$PY" scripts/scrapeo_total.py --dir "$DIR" --cadenas "$cadena" --sin-excel \
    || echo "!!! $cadena terminó con error o pasó el tope ($(tope "$cadena"))"
done

echo "=== Excel liviano $(date +%H:%M:%S)"
"$PY" scripts/scrapeo_liviano.py --dir "$DIR" > "$DIR/liviano.log" 2>&1 || echo "!!! no se pudo armar el Excel liviano (ver liviano.log)"
date +%H:%M:%S > "$DIR/LISTO"
echo "=== Listo $(cat "$DIR/LISTO")"
