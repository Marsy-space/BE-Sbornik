# Скрипт проверки безопасности для проекта "Сборник рецептов"
set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${GREEN}1. Поднимаем систему через Docker Compose${NC}"
docker compose up -d --wait

echo -e "${GREEN}2. Проверка зависимостей Python (pip-audit)${NC}"
pip install pip-audit > /dev/null 2>&1 || true
pip-audit --desc on --fix --dry-run || echo -e "${RED}Найдены уязвимости в Python-зависимостях!${NC}"

echo -e "${GREEN}3. Проверка зависимостей Node.js (npm audit)${NC}"
if [ -d "../recipe_box_front" ]; then
    cd ../recipe_box_front
    npm audit --audit-level=high || echo -e "${RED}Найдены уязвимости в JS-зависимостях!${NC}"
    cd ../BE-Sbornik
else
    echo "Папка recipe_box_front не найдена, пропускаем npm audit."
fi

echo -e "${GREEN}4. Сканирование Docker-образов (Trivy)${NC}"
IMAGE_NAME=$(docker compose images -q backend)
if [ -n "$IMAGE_NAME" ]; then
    docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy image --severity CRITICAL,HIGH --exit-code 1 "$IMAGE_NAME" || echo -e "${RED}Trivy нашел критические уязвимости в образе!${NC}"
else
    echo "Не удалось определить образ бэкенда."
fi

echo -e "${GREEN}5. Поиск секретов в истории Git (Gitleaks)${NC}"
docker run --rm -v "$PWD":/repo zricethezav/gitleaks:latest detect --source /repo --verbose || echo -e "${RED}Gitleaks нашел секреты в истории репозитория!${NC}"

echo -e "${GREEN}ПРОВЕРКА ЗАВЕРШЕНА${NC}"