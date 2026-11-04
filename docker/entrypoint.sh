#!/usr/bin/env bash
set -e

# Seed ChromaDB si está vacía
if [ ! -f "$PERSIST_DIRECTORY/chroma.sqlite3" ]; then
    echo "Copiando base de conocimiento (seed)..."
    if [ -d "/seed/chroma_db" ]; then
        cp -r /seed/chroma_db/* "$PERSIST_DIRECTORY/"
        echo "Conocimiento municipal indexado."
    else
        echo "Aviso: No se encontró directorio de seed."
    fi
fi

echo "Arrancando el chatbot municipal..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${APP_PORT:-8000}" --ws wsproto
