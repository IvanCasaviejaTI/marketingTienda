#!/usr/bin/env bash
# Las campañas de la competencia del día: el Excel que Valentina le manda a
# marketing de lunes a viernes (skill campanas-competencia).
#
# Lo lanza la rutina en segundo plano (nohup) y lo va mirando: tarda de 10 a
# 15 minutos con OCR (3 o 4 sin) y en la nube un comando no puede esperar más
# de 10. Al terminar deja LISTO en la carpeta.
#
#     nohup bash backend/scripts/campanas/campanas_del_dia.sh /tmp/campanas > /tmp/campanas.log 2>&1 &
#
# Qué hace:
#   1. Arma su propio Python 3.11 en DIR/venv, como precios_de_la_semana.sh: en
#      la nube, pip con el python3 del sistema falla. Instala requests,
#      beautifulsoup4, lxml y openpyxl y, si se puede, el OCR gratis
#      (rapidocr-onnxruntime). Si el OCR no se instala, corre con --sin-ocr y
#      lo dice.
#   2. Con la clave del Storage (PRECIOS_S3_*), baja los JSON de los últimos
#      días a DIR/historial (el último es contra el que se compara «Nuevas
#      hoy») y, al terminar, sube el JSON y el Excel de hoy. Sin la clave, lo
#      dice y sigue sin historial.
#   3. Corre campanas_del_dia.py: deja DIR/campanas_AAAA-MM-DD.json y .xlsx.
#   4. Arma DIR/resumen.json para el mail (resumen_del_dia.py).
#
# Variables:
#   PYTHON           un Python ya preparado (una PC con su venv); si no, arma el suyo.
#   SIN_OCR=1        no lee el texto de las imágenes.
#   FECHA=AAAA-MM-DD por defecto, hoy en Uruguay.
#   DIAS_HISTORIAL=N cuántos días anteriores baja (por defecto, 10).
#   SIN_SUBIR=1      no sube nada al Storage (para probar).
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

OCR=()
if [ -n "${SIN_OCR:-}" ]; then
  OCR=(--sin-ocr)
  echo "=== Sin OCR: SIN_OCR"
else
  ocr_anda() { "$PY" -c "from rapidocr_onnxruntime import RapidOCR" > /dev/null 2>&1; }
  if ! ocr_anda; then
    echo "=== Instalando el OCR $(date +%H:%M:%S)"
    "$PY" -m pip install -q --prefer-binary rapidocr-onnxruntime > "$DIR/ocr.log" 2>&1
    # En un servidor sin pantalla falta libGL y el opencv común no carga: va el «headless».
    if ! ocr_anda; then
      "$PY" -m pip uninstall -q -y opencv-python >> "$DIR/ocr.log" 2>&1
      "$PY" -m pip install -q --prefer-binary opencv-python-headless >> "$DIR/ocr.log" 2>&1
    fi
  fi
  if ! ocr_anda; then
    OCR=(--sin-ocr)
    echo "=== Sin OCR: no se pudo instalar (ver $DIR/ocr.log). El Excel sale igual, sin el texto de las imágenes."
  fi
fi

FECHA="${FECHA:-$("$PY" -c 'import datetime as d; print((d.datetime.now(d.timezone.utc) - d.timedelta(hours=3)).date())')}"
echo "=== Campañas del $FECHA $(date +%H:%M:%S)"

# 2. El historial
ANTERIOR=()
HAY_CLAVE=""
if [ -n "${PRECIOS_S3_KEY_ID:-}" ] && [ -n "${PRECIOS_S3_SECRET:-}" ] && [ -n "${PRECIOS_S3_ENDPOINT:-}" ]; then
  HAY_CLAVE=1
  "$PY" -c "import boto3" > /dev/null 2>&1 || "$PY" -m pip install -q --prefer-binary boto3 > "$DIR/boto3.log" 2>&1 \
    || echo "!!! no se pudo instalar boto3 (ver $DIR/boto3.log)"
  rm -rf "$DIR/historial"
  "$PY" "$AQUI/historial_campanas.py" bajar --destino "$DIR/historial" --fecha "$FECHA" --dias "${DIAS_HISTORIAL:-10}" \
    || echo "!!! no se pudo bajar el historial: «Nuevas hoy» compara con lo que haya en $DIR"
  ultimo="$(ls "$DIR"/historial/20??-??-??.json 2>/dev/null | sort | tail -1)"
  if [ -n "$ultimo" ]; then
    ANTERIOR=(--anterior "$ultimo")
    echo "=== «Nuevas hoy» contra $(basename "$ultimo" .json)"
  else
    echo "=== Todavía no hay días guardados: hoy todo sale como nuevo"
  fi
else
  echo "=== Sin historial: falta la clave del Storage (PRECIOS_S3_*). «Nuevas hoy» compara con lo que haya en $DIR."
fi

# 3. El scrapeo (con tope: si algo se cuelga, igual termina y dice qué pasó)
timeout 40m "$PY" "$AQUI/campanas_del_dia.py" --salida "$DIR" --fecha "$FECHA" ${ANTERIOR[@]+"${ANTERIOR[@]}"} ${OCR[@]+"${OCR[@]}"}
rc=$?
if [ "$rc" -eq 124 ]; then
  echo "!!! el scrapeo pasó su tope (40 minutos)"
elif [ "$rc" -ne 0 ]; then
  echo "!!! el scrapeo terminó con error (código $rc)"
fi

# 4. El resumen para el mail y la subida al historial
if [ -f "$DIR/campanas_$FECHA.json" ]; then
  "$PY" "$AQUI/resumen_del_dia.py" --hoy "$DIR/campanas_$FECHA.json" --historial "$DIR/historial" > "$DIR/resumen.json" \
    || echo "!!! no se pudo armar el resumen"
  if [ -n "${SIN_SUBIR:-}" ]; then
    echo "=== Sin subida: SIN_SUBIR"
  elif [ -n "$HAY_CLAVE" ]; then
    "$PY" "$AQUI/historial_campanas.py" subir --carpeta "$DIR" --fecha "$FECHA" || echo "!!! no se pudo guardar el día en el historial"
  fi
fi
date +%H:%M:%S > "$DIR/LISTO"
echo "=== Listo $(cat "$DIR/LISTO")"
