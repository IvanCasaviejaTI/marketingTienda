#!/usr/bin/env bash
# Las campañas de la competencia del día, del lado de Valentina (skill campanas-competencia).
#
# Desde el 07/12/2026 el scrapeo lo hace el servidor de la plataforma, de lunes a viernes a las
# 7:30 (corrida_en_la_plataforma.py). Esto baja su resultado y, si hace falta, lo completa desde
# la nube. Lo lanza la rutina en segundo plano y lo va mirando (en la nube un comando no puede
# esperar más de 10 minutos). Al terminar deja LISTO en la carpeta.
#
#     nohup bash backend/scripts/campanas/campanas_del_dia.sh /tmp/campanas > /tmp/campanas.log 2>&1 &
#
# Qué hace:
#   1. Arma su propio Python en DIR/venv (requests, beautifulsoup4, lxml, openpyxl: los usa solo
#      si hay que completar desde la nube).
#   2. Espera a que la corrida de la plataforma de hoy termine (hasta ESPERA_MIN, 30 minutos) y
#      baja el día, su Excel, el historial, las lecturas de Valentina y los banners que le faltan
#      leer (plataforma_campanas.py). El historial se reintenta una vez; si no anda, lo dice.
#   3. Las cadenas que no salieron en la plataforma (o todas, si la corrida no está) las corre
#      directo desde la nube y las suma (completar_desde_la_nube.py). FarmaShop y Botiga no:
#      bloquean la nube.
#   4. Rehace DIR/resumen.json y deja DIR/pendientes.json: los banners que Valentina tiene que
#      mirar (lecturas_valentina.py).
#   5. Los lunes (por FECHA), lo de la presentación de GDU que va en el mail (presentacion_gdu.py):
#      python-pptx en el venv, las secciones del día y todos los banners de Disco, Devoto y Géant
#      (también los ya leídos) en DIR/banners_gdu. No frena nada: sin eso, sale con lo que haya.
#
# Variables:
#   VIP_API, VIP_EMAIL, VIP_CLAVE  la cuenta de Valentina en la plataforma (las pone la rutina; sin
#                    ellas, todo sale desde la nube y lo dice).
#   PYTHON           un Python ya preparado (una PC con su venv); si no, arma el suyo.
#   FECHA=AAAA-MM-DD por defecto, hoy en Uruguay.
#   ESPERA_MIN=N     cuánto esperar a la plataforma (por defecto, 30).
#   TOPE_BANNERS=N   cuántos banners nuevos por día, a lo sumo (por defecto, 150).
set -u
DIR="${1:-/tmp/campanas}"
AQUI="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$DIR"
rm -f "$DIR/LISTO"
export PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8

# 1. El Python
if [ -n "${PYTHON:-}" ]; then
  PY="$PYTHON"
else
  if [ ! -x "$DIR/venv/bin/python" ]; then
    BASE="$(command -v python3.11 || command -v python3)"
    echo "=== Instalando ($("$BASE" --version 2>&1)) $(date +%H:%M:%S)"
    "$BASE" -m venv "$DIR/venv" || echo "!!! no se pudo armar el venv"
  fi
  PY="$DIR/venv/bin/python"
  "$PY" -m pip install -q --prefer-binary requests beautifulsoup4 lxml openpyxl > "$DIR/pip.log" 2>&1 \
    || { echo "!!! no se pudieron instalar las dependencias (ver $DIR/pip.log)"; date +%H:%M:%S > "$DIR/LISTO"; exit 1; }
fi

FECHA="${FECHA:-$("$PY" -c 'import datetime as d; print((d.datetime.now(d.timezone.utc) - d.timedelta(hours=3)).date())')}"
DIA="$DIR/campanas_$FECHA.json"
P="$AQUI/plataforma_campanas.py"
echo "=== Campañas del $FECHA $(date +%H:%M:%S)"

# 2. La corrida de la plataforma
HISTORIAL="sin la cuenta de la plataforma"
BAJADO=0
if [ -n "${VIP_API:-}" ] && [ -n "${VIP_EMAIL:-}" ] && [ -n "${VIP_CLAVE:-}" ]; then
  "$PY" "$P" esperar --fecha "$FECHA" --minutos "${ESPERA_MIN:-30}" > "$DIR/estado_plataforma.json"
  case $? in
    0) echo "=== La plataforma terminó la corrida de hoy" ;;
    3) echo "!!! La corrida de la plataforma no terminó bien o no terminó a tiempo (ver $DIR/estado_plataforma.json)" ;;
    *) echo "!!! No se pudo preguntar a la plataforma: $(tail -1 "$DIR/estado_plataforma.json")" ;;
  esac
  if "$PY" "$P" bajar --fecha "$FECHA" --destino "$DIR" --tope "${TOPE_BANNERS:-150}" > "$DIR/bajada.json"; then
    BAJADO=1
    HISTORIAL="$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["historial"])' "$DIR/plataforma.json")"
    echo "=== Bajado de la plataforma: $(cat "$DIR/bajada.json")"
  else
    HISTORIAL="fallo: no se pudo bajar de la plataforma"
    echo "!!! No se pudo bajar de la plataforma: $(tail -1 "$DIR/bajada.json")"
  fi
else
  echo "!!! Faltan VIP_API, VIP_EMAIL y VIP_CLAVE: no se puede usar la plataforma. Todo sale desde la nube."
fi
[ "$HISTORIAL" = "ok" ] || echo "!!! Historial: $HISTORIAL"
printf '%s\n' "$HISTORIAL" > "$DIR/historial.estado"

# 3. Lo que falta, desde la nube
"$PY" "$AQUI/completar_desde_la_nube.py" faltan --dia "$DIA" > "$DIR/faltan.json"
CORRER="$("$PY" -c 'import json,sys; print(",".join(json.load(open(sys.argv[1], encoding="utf-8"))["correr"]))' "$DIR/faltan.json")"
if [ -n "$CORRER" ]; then
  echo "=== Desde la nube: $CORRER"
  ANTERIOR=()
  ultimo="$(ls "$DIR"/historial/20??-??-??.json 2>/dev/null | sort | tail -1)"
  [ -n "$ultimo" ] && ANTERIOR=(--anterior "$ultimo")
  rm -rf "$DIR/directo"
  timeout 30m "$PY" "$AQUI/campanas_del_dia.py" --salida "$DIR/directo" --fecha "$FECHA" --sin-ocr \
    --camino "Valentina directo" --solo-cadenas "$CORRER" ${ANTERIOR[@]+"${ANTERIOR[@]}"} > "$DIR/directo.log" 2>&1 \
    || echo "!!! la corrida desde la nube terminó con error (ver $DIR/directo.log)"
  if [ -f "$DIR/directo/campanas_$FECHA.json" ]; then
    "$PY" "$AQUI/completar_desde_la_nube.py" unir --dia "$DIA" --directo "$DIR/directo/campanas_$FECHA.json" \
      || echo "!!! no se pudo sumar lo de la nube"
  fi
else
  echo "=== No hace falta completar nada desde la nube"
fi

# 4. El resumen y los banners para leer
if [ -f "$DIA" ]; then
  "$PY" "$AQUI/resumen_del_dia.py" --hoy "$DIA" --historial "$DIR/historial" > "$DIR/resumen.json" \
    || echo "!!! no se pudo armar el resumen"
  "$PY" "$AQUI/lecturas_valentina.py" pendientes --dia "$DIA" --lecturas "$DIR/lecturas.json" \
    --banners "$DIR/banners_para_leer" --tope "${TOPE_BANNERS:-150}" > "$DIR/pendientes.json" \
    || echo "!!! no se pudo armar la lista de banners para leer"
else
  echo "!!! No hay resultado del día: ni la plataforma ni la nube"
fi

# 5. Los lunes, lo de la presentación de GDU (Ivan, 15/12/2026: «una PPT… que solo lo mande los lunes»)
LUNES="$("$PY" -c 'import datetime,sys; print(int(datetime.date.fromisoformat(sys.argv[1]).weekday() == 0))' "$FECHA" 2>/dev/null)"
if [ "$LUNES" = "1" ] && [ -f "$DIA" ]; then
  if [ -z "${PYTHON:-}" ]; then
    "$PY" -m pip install -q --prefer-binary python-pptx tzdata >> "$DIR/pip.log" 2>&1 \
      || echo "!!! no se pudo instalar python-pptx: hoy el mail sale sin la presentación de GDU"
  fi
  if [ "$BAJADO" = "1" ]; then
    if timeout 5m "$PY" "$P" presentacion --fecha "$FECHA" --dia "$DIA" --destino "$DIR" > "$DIR/presentacion.json"; then
      echo "=== Para la presentación de GDU: $(cat "$DIR/presentacion.json")"
    else
      echo "!!! no se pudieron bajar los banners de GDU: la presentación sale con los que haya"
    fi
  fi
fi
date +%H:%M:%S > "$DIR/LISTO"
echo "=== Listo $(cat "$DIR/LISTO")"
