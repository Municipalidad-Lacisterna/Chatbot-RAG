#!/usr/bin/env bash
# Descarga e indexa los documentos públicos de la carpeta municipal.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="${PROJECT_DIR:-$(dirname "$SCRIPT_DIR")}"
DATA_DIR="${DATA_DIR:-$PROJECT_DIR/data}"
export DATA_DIR
LOG_FILE="${LOG_FILE:-/tmp/gdown_sync.log}"
PYTHON="${PYTHON:-$PROJECT_DIR/.venv/bin/python}"
if [ ! -x "$PYTHON" ]; then
  PYTHON="$PROJECT_DIR/venv/bin/python"
fi
if [ ! -x "$PYTHON" ]; then
  PYTHON="$(command -v python3 || command -v python)"
fi
inventario=("$PYTHON" "$SCRIPT_DIR/drive_inventory.py")
if [ -n "${DRIVE_URL:-}" ]; then
  inventario+=("$DRIVE_URL")
fi

if [ "${SKIP_INGESTION:-0}" = "1" ]; then
  exec "${inventario[@]}"
fi

log() {
  printf '%s — %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" | tee -a "$LOG_FILE"
}

mkdir -p "$DATA_DIR"
exec 9>"$DATA_DIR/.drive-sync.lock"
flock -n 9 || { log "Ya hay una sincronización de Drive en curso."; exit 1; }
stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT

log "=== INICIO sincronización (gdown) ==="
resultado=0
"${inventario[@]}" --download-to "$stage" >>"$LOG_FILE" 2>&1 || resultado=1
if [ -n "$(find "$stage" -type f -print -quit)" ]; then
  if [ -n "${BACKUP_DIR:-}" ]; then
    mkdir -p "$BACKUP_DIR"
    cp -a "$stage"/. "$BACKUP_DIR"/
  fi
  cp -a "$stage"/. "$DATA_DIR"/
  log "Indexando documentos en el chatbot..."
  (cd "$PROJECT_DIR" && "$PYTHON" -m app.ingestion) >>"$LOG_FILE" 2>&1 || resultado=1
  while IFS= read -r -d '' archivo; do
    if [ -f "$DATA_DIR/$archivo" ]; then
      log "Indexación pendiente: $archivo"
      resultado=1
    fi
  done < <(find "$stage" -type f -printf '%P\0')
fi

if [ "$resultado" -ne 0 ]; then
  log "=== FIN sincronización con errores; revisa el registro ==="
  exit 1
fi
log "=== FIN sincronización OK ==="
