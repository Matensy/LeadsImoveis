#!/bin/sh
# Build na Vercel (configurado em vercel.json -> buildCommand).
# Acha um Python 3, tenta instalar o Pillow e gera o site em site/.
# Se o Pillow não instalar, o build usa as fotos já processadas
# (site/img/cache.json); só falha se houver foto nova ou alterada.
set -e

PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3 python; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo "Python 3 não encontrado no ambiente de build." >&2
  exit 1
fi
echo "Usando $("$PY" --version 2>&1)"

"$PY" -m pip install --quiet --disable-pip-version-check pillow 2>/dev/null \
  || "$PY" -m pip install --quiet --disable-pip-version-check --user pillow 2>/dev/null \
  || echo "Pillow não instalado: usando as imagens já processadas."

PYTHONIOENCODING=utf-8 "$PY" tools/build.py
