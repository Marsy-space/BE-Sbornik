#!/usr/bin/env bash
# Скрипт проверки безопасности для проекта "Сборник рецептов"
set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
NC='\033[0m'
COMPOSE_CMD="docker compose --project-directory . -f deploy/docker-compose.yml"

echo -e "${GREEN}1. Поднимаем backend и db через Docker Compose${NC}"
$COMPOSE_CMD up -d --wait

echo -e "${GREEN}2. Проверка зависимостей Python (pip-audit)${NC}"
PYTHON_BIN=$(command -v python || command -v py || true)
if [ -z "$PYTHON_BIN" ]; then
    echo -e "${RED}Python не найден в PATH. Запускайте pip-audit через Docker.${NC}"
else
    "$PYTHON_BIN" -m pip install --user pip-audit > /dev/null 2>&1 || true
    "$PYTHON_BIN" -m pip_audit -r requirements.txt --desc on || echo -e "${RED}Найдены уязвимости в Python-зависимостях!${NC}"
fi

echo -e "${GREEN}3. Проверка зависимостей Node.js (npm audit)${NC}"
FRONT_DIR=""
for d in "../recipe_box_front" "../../recipe_box_front"; do
    if [ -d "$d" ]; then FRONT_DIR="$d"; break; fi
done
if [ -n "$FRONT_DIR" ]; then
    ( cd "$FRONT_DIR" && npm audit --audit-level=high ) || echo -e "${RED}Найдены уязвимости в JS-зависимостях!${NC}"
else
    echo "Папка recipe_box_front не найдена, пропускаем npm audit."
fi

echo -e "${GREEN}4. Сканирование Docker-образа backend (Trivy)${NC}"
IMAGE_NAME=$($COMPOSE_CMD images -q backend)
if [ -n "$IMAGE_NAME" ]; then
    docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy image --severity CRITICAL,HIGH "$IMAGE_NAME" || echo -e "${RED}Trivy нашел уязвимости в образе backend!${NC}"
else
    echo "Не удалось определить образ бэкенда."
fi

echo -e "${GREEN}5. Поиск секретов в истории Git (Gitleaks)${NC}"
docker run --rm -v "$PWD":/repo zricethezav/gitleaks:latest detect --source /repo --verbose || echo -e "${RED}Gitleaks нашел секреты в репозитории!${NC}"

echo -e "${GREEN}ПРОВЕРКА ЗАВЕРШЕНА${NC}"