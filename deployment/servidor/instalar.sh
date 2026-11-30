#!/usr/bin/env bash
# Instala y levanta el sistema en un servidor Ubuntu propio (on-premise).
# Uso (desde la carpeta del repositorio clonado):   bash deployment/servidor/instalar.sh
# - Instala Docker Engine + Compose si no están.
# - Crea .env con contraseñas aleatorias (solo si no existe) y muestra las claves de demostración.
# - Construye y levanta los 11 contenedores y espera a que estén sanos.
set -euo pipefail
cd "$(dirname "$0")/../.."

if ! command -v docker >/dev/null 2>&1; then
  echo "==> Instalando Docker (requiere sudo)…"
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER"
  echo "Docker instalado. Cierre sesión y vuelva a entrar (o ejecute 'newgrp docker') y repita este script."
  exit 0
fi

MEM_MB=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)
if [ "$MEM_MB" -lt 3500 ]; then
  echo "ADVERTENCIA: el equipo tiene ${MEM_MB} MB de RAM; se recomiendan al menos 4 GB."
fi

if [ ! -f .env ]; then
  echo "==> Creando .env con contraseñas aleatorias"
  cp .env.example .env
  for v in POSTGRES_PASSWORD REDIS_PASSWORD RABBITMQ_PASSWORD INTERNAL_API_KEY; do
    sed -i "s|^$v=.*|$v=$(openssl rand -hex 16)|" .env
  done
  sed -i "s|^JWT_SECRET=.*|JWT_SECRET=$(openssl rand -hex 32)|" .env
  for v in ADMIN_PASSWORD ANALISTA_PASSWORD GRAFANA_PASSWORD; do
    pref=$(echo "$v" | cut -d_ -f1 | sed 's/.*/\L&/; s/./\U&/')
    sed -i "s|^$v=.*|$v=${pref}-$(openssl rand -hex 5)|" .env
  done
  chmod 600 .env
fi

echo "==> Construyendo y levantando (la primera vez tarda 5-10 min)…"
docker compose up -d --build --wait --wait-timeout 600
docker compose ps --format 'table {{.Service}}\t{{.Status}}'

IP=$(hostname -I | awk '{print $1}')
echo
echo "Sistema listo:"
echo "  Aplicación : http://${IP}:8080   (o http://localhost:8080 en este equipo)"
echo "  Swagger    : http://${IP}:8080/api/docs"
echo "  Grafana    : http://${IP}:3000"
echo "Claves de demostración (guárdelas en un lugar seguro, no las publique):"
grep -E '^(ADMIN_PASSWORD|ANALISTA_PASSWORD|GRAFANA_PASSWORD)=' .env
echo
echo "Acceso HTTPS público opcional (Cloudflare Tunnel):"
echo "  curl -fsSL -o cloudflared.deb https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb"
echo "  sudo dpkg -i cloudflared.deb && cloudflared tunnel --url http://localhost:8080"
