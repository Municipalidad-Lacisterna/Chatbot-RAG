#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

echo "========================================================="
echo "Despliegue Automatizado - Cisternin"
echo "========================================================="

if [ ! -f ".env" ]; then
    echo "No se encontró '.env'. Copiando plantilla desde '.env.example'..."
    cp .env.example .env
    echo "Por favor, edita el archivo .env con tu API Key y vuelve a ejecutar ./deploy.sh"
    exit 1
fi

source .env

if command -v docker-compose &> /dev/null; then
    COMPOSE_CMD="docker-compose"
elif docker compose version &> /dev/null; then
    COMPOSE_CMD="docker compose"
else
    echo "ERROR: No se encontró Docker Compose instalado."
    exit 1
fi

PROFILES="--profile cron"

if [ -n "$DOMAIN_NAME" ] && [ "$DOMAIN_NAME" != "localhost" ]; then
    echo "Dominio '$DOMAIN_NAME' detectado. Habilitando HTTPS automático (Caddy)."
    PROFILES="$PROFILES --profile web"
fi

echo "========================================================="
echo "Construyendo y levantando contenedores..."
echo "Comando: $COMPOSE_CMD $PROFILES up -d --build"
echo "========================================================="

$COMPOSE_CMD $PROFILES up -d --build

echo "========================================================="
echo "Despliegue completado."
echo "Puedes ver los logs con: $COMPOSE_CMD logs -f"
echo "========================================================="
