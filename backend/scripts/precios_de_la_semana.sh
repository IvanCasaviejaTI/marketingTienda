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
# del Storage, sus links de descarga (links.json). Deja también cadenas.tsv
# (una línea por cadena: cadena, código de salida, inicio y fin en segundos
# desde 1970; 124 = pasó su tope) y resumen.json, que son lo que lee el
# veredicto (veredicto_scrapeo.py). Y el control de precios (Ivan, 09/12/2026:
# «que los precios correspondan realmente a los precios que se muestran en la
# web»): verificacion_precios.json, que también lee el veredicto.
#
# Variables:
#   CADENAS="Ta-Ta ElDorado"  solo esas (separadas por espacio, cualquiera de TODAS;
#                             por defecto, las de LUNES). Una corrida con CADENAS NUNCA sube al
#                             Storage: la subida deja en el bucket solo lo que
#                             subió y reemplazaría los archivos de toda la semana
#                             por los de esas cadenas (soporte del scrapeo, 02/12/2026).
#   SOLO_BAJAR=1              solo baja: no arma los Excel ni sube.
#   PYTHON                    un Python ya preparado (una PC con su venv, o el
#                             /tmp/venv del soporte); si no, arma el suyo.
#   LIMITE_PAGINAS=N          para probar rápido (el veredicto dice LIMITADA).
#   TOPE_POR_CADENA=30s       pisa los topes de todas (para probar).
#   HISTORIA=drive            dónde va la historia de precios de LOi, Sodimac y Super en Casa
#                             (historia_precios.py, «Precio sin cambios desde»): por defecto «auto»,
#                             el Drive si hay su permiso en las variables de entorno. En la PC de
#                             la oficina, «drive» usa el de autorizar_drive.py (Super en Casa se
#                             baja desde ahí); «no», ningún lado.
set -u
DIR="${1:-/tmp/precios}"
# Las cadenas que se saben bajar. La misma lista está en veredicto_scrapeo.py
# (CADENAS): tests/test_precios_de_la_semana_sh.py lo controla. Desde el
# 09/12/2026, las 22 de Buscar precios (GDU son Disco, Devoto y Géant), y Super
# en Casa y Sodimac, del pedido de Ivan de ese día.
TODAS="GDU Ta-Ta ElDorado LOi FarmaShop Pigalle Electrohogar CoverCompany Farmacity SanRoque ElClon Mosca Divino Botiga DIMM Stienda ZonaTecno AMV Fama EstacionHogar SuperEnCasa Sodimac"
# Las que se bajan los lunes (veredicto_scrapeo.DEL_LUNES): desde el 29/12/2026,
# el scrapeo total, todas las de TODAS con todas sus sucursales menos las que no
# dejan entrar al servidor (veredicto_scrapeo.NO_DESDE_EL_SERVIDOR): Super en
# Casa (servidores de fuera de Uruguay) y, desde el 29/12/2026, Electrohogar (su
# verificación anti-robots). Esas se bajan desde la PC de la oficina, con
# CADENAS="Electrohogar SuperEnCasa". Del 14/12 al 28/12 era solo lo de pricing;
# eso sigue siendo el adjunto del mail (el liviano: veredicto_scrapeo.DEL_ADJUNTO
# y SUCURSALES_GDU_DEL_ADJUNTO).
LUNES="GDU Ta-Ta ElDorado LOi FarmaShop Pigalle CoverCompany Farmacity SanRoque ElClon Mosca Divino Botiga DIMM Stienda ZonaTecno AMV Fama EstacionHogar Sodimac"
LISTA="${CADENAS:-$LUNES}"
# Topes (estimado del 01/12/2026: la corrida entera, 1 a 2 horas). GDU baja
# ~66.000 productos × 72 sucursales (~30 min); FarmaShop tiene páginas de 10
# a 25 s (30 a 75 min); las demás son chicas. Las cinco del 07/12/2026,
# medidas desde una PC: Farmacity 2 min, Mosca 12 (el catálogo y después la
# moneda de cada producto), Divino 3, San Roque 7 y El Clon 11 (estas dos van
# de a una página de 12: ~640 y ~1.000 páginas, en un sitio lento). Las siete
# del 09/12/2026, desde una PC: Botiga 4 min, DIMM, Zona Tecno y AMV ~1,5 cada
# una, Stienda menos de 1, Fama ~5 y Estación Hogar ~6 (una página por
# producto, ocho a la vez). Super en Casa: ~1.100 páginas de 200 de sus 59
# locales, de a dos (~12 min desde una PC); Sodimac: ~480 páginas de 40, de a
# dos departamentos (~5 min). Con todos los topes, el peor caso es ~11 h.
# TOPE_POR_CADENA pisa todos (para probar).
tope() {
  if [ -n "${TOPE_POR_CADENA:-}" ]; then echo "$TOPE_POR_CADENA"; return; fi
  case "$1" in GDU) echo 60m ;; FarmaShop) echo 90m ;; ElDorado) echo 45m ;; Ta-Ta) echo 30m ;;
    ElClon) echo 40m ;; SanRoque) echo 30m ;; Mosca) echo 30m ;; Fama) echo 30m ;; EstacionHogar) echo 30m ;;
    SuperEnCasa) echo 40m ;; Sodimac) echo 30m ;;
    *) echo 20m ;; esac
}
cd "$(dirname "$0")/.."
mkdir -p "$DIR"
rm -f "$DIR/LISTO"

# Lo de una corrida anterior en esta misma carpeta pasa a anterior/ (pisa la de
# antes). En una PC, una cadena que fallaba dejaba el JSONL de la semana pasada
# y el Excel lo tomaba como de esta. corrida.log no se toca: es la salida de
# este mismo script. cache/ (el token de GDU) y venv/ tampoco.
previos=()
for f in "$DIR"/*.jsonl "$DIR"/*.jsonl.tmp "$DIR"/resumen.json "$DIR"/resumen_semana.json "$DIR"/cadenas.tsv \
         "$DIR"/excel "$DIR"/pip.log "$DIR"/liviano.log "$DIR"/por_sucursal.log "$DIR"/boto3.log "$DIR"/subir.log \
         "$DIR"/veredicto.json "$DIR"/archivos.md "$DIR"/"Precios competencia "*.xlsx \
         "$DIR"/muestra_*.json "$DIR"/verificacion_precios.json "$DIR"/control_de_precios.log; do
  if [ -e "$f" ]; then previos+=("$f"); fi
done
if [ "${#previos[@]}" -gt 0 ]; then
  rm -rf "$DIR/anterior" && mkdir -p "$DIR/anterior" && mv "${previos[@]}" "$DIR/anterior/"
  echo "=== Lo de la corrida anterior quedó en $DIR/anterior"
fi
: > "$DIR/cadenas.tsv"

# Los módulos de la app piden estas variables al importarse (GDU lee la
# cotización del dólar con el servicio de la app). Valores de relleno, como en
# el CI: no se conecta a ninguna base.
export DATABASE_URL="${DATABASE_URL:-postgresql+asyncpg://relleno:relleno@localhost:5432/relleno}"
export APP_SECRET_KEY="${APP_SECRET_KEY:-relleno}"
export ENCRYPTION_KEY="${ENCRYPTION_KEY:-Y2q_vIGd2FgQ4CqY3Fh3du3ZehOWmx4pVHPfpJC44bA=}"
# El log de cada cadena, línea por línea: con búfer, una cadena que pasa su tope
# (timeout la mata) se llevaba todo lo que había hecho, y el veredicto y el
# pedido técnico quedaban sin pistas (prueba del 02/12/2026).
export PYTHONUNBUFFERED=1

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
if [ -n "${LIMITE_PAGINAS:-}" ]; then
  LIMITE=(--limite-paginas "$LIMITE_PAGINAS")
  echo "=== Con LIMITE_PAGINAS=$LIMITE_PAGINAS: para probar (el veredicto no juzga la cobertura)"
fi

for cadena in $LISTA; do
  echo "=== $cadena $(date +%H:%M:%S) (tope $(tope "$cadena"))"
  inicio="$(date +%s)"
  timeout "$(tope "$cadena")" "$PY" scripts/scrapeo_total.py --dir "$DIR" --cadenas "$cadena" --sin-excel --historia "${HISTORIA:-auto}" ${LIMITE[@]+"${LIMITE[@]}"}
  rc=$?
  printf '%s\t%s\t%s\t%s\n' "$cadena" "$rc" "$inicio" "$(date +%s)" >> "$DIR/cadenas.tsv"
  if [ "$rc" -eq 124 ]; then
    echo "!!! $cadena pasó su tope ($(tope "$cadena"))"
  elif [ "$rc" -ne 0 ]; then
    echo "!!! $cadena terminó con error (código $rc)"
  fi
done

# El control de precios (verificar_precios.py): 15 productos al azar de cada
# cadena que se bajó, consultados en vivo con el código del chequeo diario de
# las listas. Lo lee el veredicto: una cadena con otro precio que la web es HAY
# QUE ARREGLAR. También con SOLO_BAJAR, que es lo que usa la reproducción del
# soporte: sin él, el veredicto de una prueba no puede decir si los precios
# quedaron bien. Unos minutos (casi todo es esperar a los sitios); 20 de tope.
echo "=== Control de precios $(date +%H:%M:%S)"
# shellcheck disable=SC2086  # LISTA va partida: una cadena por argumento
timeout 20m "$PY" scripts/verificar_precios.py --dir "$DIR" --cadenas $LISTA > "$DIR/control_de_precios.log" 2>&1 \
  || echo "!!! no se pudo hacer el control de precios (ver control_de_precios.log)"

if [ -n "${SOLO_BAJAR:-}" ]; then
  echo "=== Sin Excel ni subida: SOLO_BAJAR (solo se baja)"
else
  # El adjunto del mail: solo lo de pricing (29/12/2026; el liviano elige esas filas).
  echo "=== Excel liviano $(date +%H:%M:%S)"
  "$PY" scripts/scrapeo_liviano.py --dir "$DIR" > "$DIR/liviano.log" 2>&1 || echo "!!! no se pudo armar el Excel liviano (ver liviano.log)"
  # Los links del mail, el total (Ivan, 02/12/2026): una fila por producto y sucursal,
  # un Excel por cadena (todas las bajadas), en partes de menos de 50 MB.
  echo "=== Excel por sucursal $(date +%H:%M:%S)"
  "$PY" scripts/scrapeo_por_sucursal.py --dir "$DIR" > "$DIR/por_sucursal.log" 2>&1 || echo "!!! no se pudo armar el Excel por sucursal (ver por_sucursal.log)"
  # Y se suben al Storage de la plataforma, con un link de 7 días cada uno y el
  # de la página «Descargar todo», que junta las partes en el navegador
  # (excel/links.json, para el mail). Solo con la corrida completa y la clave
  # S3: subir_precios.py, después de subir, borra todo lo demás del bucket.
  if [ -n "${CADENAS:-}" ]; then
    echo "=== Sin subida: corrida parcial (la subida reemplaza los archivos de toda la semana)"
  elif [ -z "${PRECIOS_S3_KEY_ID:-}" ]; then
    echo "=== Sin subida: no hay clave del Storage"
  else
    echo "=== Subida al Storage $(date +%H:%M:%S)"
    "$PY" -m pip install -q --prefer-binary boto3 > "$DIR/boto3.log" 2>&1 || echo "!!! no se pudo instalar boto3 (ver boto3.log)"
    "$PY" scripts/subir_precios.py --destino "$DIR/excel" > "$DIR/subir.log" 2>&1 || echo "!!! no se pudieron subir los Excel (ver subir.log)"
  fi
fi
date +%H:%M:%S > "$DIR/LISTO"
echo "=== Listo $(cat "$DIR/LISTO")"
