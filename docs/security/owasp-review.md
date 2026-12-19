# Отчет по проверке безопасности (OWASP)

**Проект:** Сборник рецептов
**Репозитории:**
* Backend: [https://github.com/Marsy-space/BE-Sbornik](https://github.com/Marsy-space/BE-Sbornik)
* Frontend: [https://github.com/polinastah/recipe_box_front](https://github.com/polinastah/recipe_box_front)

**Дата проверки:** 2026-12-19
**Среда:** Docker Compose (`backend` на `127.0.0.1:8000`, `db` Postgres 16 изолирована в сети Compose, `frontend` Nginx на `8080`)
**Проверяющие:** Морозова Ксения, Борозна Диана

## 1. Итоговая таблица

| Категория OWASP Top 10:2025 | Результат | Открытых замечаний |
| :--- | :--- | :--- |
| A01: Нарушение контроля доступа | Пройдено | 0 |
| A02: Небезопасная конфигурация | Пройдено (есть принятые риски CSP/COEP) | 3 Medium, 2 Low (ZAP) |
| A03: Сбои цепочки поставок | Пройдено (приняты риски базовых образов и dev-пакетов) | 2 (системные пакеты Docker / dev-зависимости) |
| A04: Криптографические сбои | Пройдено | 0 |
| A05: Инъекции | Пройдено (SQLAlchemy ORM, XSS-экранирование) | 0 |
| A06: Небезопасное проектирование | Пройдено (лимиты пагинации и файлов 5 МБ) | 0 |
| A07: Сбои аутентификации | Пройдено | 0 |
| A08: Сбои целостности ПО | Пройдено | 0 |
| A09: Сбои журналирования | Пройдено | 0 |
| A10: Ошибки обработки исключений | Пройдено (нет stack trace в ответах) | 0 |

## 2. Подробная таблица по OWASP Top 10:2025

| Категория | Где может проявиться в проекте | Что проверено и реализовано | Результат | Замечание (важность) |
| :--- | :--- | :--- | :--- | :--- |
| **A01: Нарушение контроля доступа** | `/recipes/{id}`, `/recipes/{id}/access`, `/admin/*`, WebSocket | Проверка прав автора/админа и `RecipeAccess` в `can_view_recipe`; проверка JWT в `/ws/chat` (нельзя подделать `role=admin` в URL) и `/ws/recipe/{id}/chat`; см. `access-matrix.md` | Пройдено | Нет |
| **A02: Небезопасная конфигурация** | `docker-compose.yml`, `nginx.conf`, CORS | Порт БД (5432) закрыт снаружи, `backend` слушает только `127.0.0.1:8000`; `CORS` ограничен доменами фронта; в `nginx.conf` добавлены `server_tokens off`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`, `COOP`, `CORP` и `CSP` (`object-src 'none'`, `base-uri 'self'`, `form-action 'self'`, `frame-ancestors 'none'`). Повторный ZAP Baseline: `0 High` | Пройдено частично | В `CSP` оставлены `'unsafe-inline'` для скриптов/стилей и `https:` для `img-src` (Medium); отсутствует `COEP` (Low) |
| **A03: Сбои цепочки поставок** | `requirements.txt`, `package.json`, образы Docker | Заменён `python-jose` на `pyjwt 2.15.1` → `pip-audit` и `Trivy (python-pkg)`: **0 уязвимостей**; `npm audit --omit=dev`: **0 уязвимостей** (6 в dev-пакетах `vitest`/`vite`/`esbuild`, не попадающих в образ Nginx). Trivy: `be-sbornik-backend` (`debian 13.8`) — 0 Critical, 51 High (без фиксов апстрима); `recipe-box-frontend` (`alpine 3.23.3`, после apk upgrade) — 5 Critical, 9 High (только в пакете nginx 1.28.3-r1 базового образа) | Пройдено (с принятыми рисками) | Уязвимости системных пакетов базовых образов (Critical/High) и dev-зависимостей |
| **A04: Криптографические сбои** | Хранение паролей, JWT | Хэширование паролей через `bcrypt`, подпись JWT ключом `SECRET_KEY` из `.env`, алгоритм фиксируется на сервере | Пройдено | Нет |
| **A05: Инъекции (SQLi / XSS)** | Поиск, формы, чаты | Параметризованные запросы SQLAlchemy ORM; вывод пользовательских текстов на фронте через `textContent` и `esc()` | Пройдено | Нет |
| **A06: Небезопасное проектирование** | Пагинация, загрузка файлов | Пагинация ограничена на сервере (`limit`), размер загружаемых фото и аватарок ограничен 5 МБ в `auth.py` и `upload.py` | Пройдено | Нет |
| **A07: Сбои аутентификации** | `/auth/login`, `/auth/register` | Единое сообщение при неверном email или пароле (`401`), проверка `is_blocked` (`403`) | Пройдено | Нет |
| **A08: Сбои целостности ПО** | Репозитории, Docker, секреты | `Gitleaks` проверил всю историю обоих репозиториев (`BE-Sbornik`: 112 коммитов, `recipe_box_front`: 103 коммита) — **0 утечек секретов**; PR проверяются по `PULL_REQUEST_TEMPLATE.md` | Пройдено | Нет |
| **A09: Сбои журналирования** | `loguru`, `/logs/client` | В логах отсутствуют пароли и JWT-токены; клиентские и серверные ошибки логируются | Пройдено | Нет |
| **A10: Ошибки обработки исключений** | Ответы API | Корректные HTTP-коды `400/401/403/404/413` без утечки traceback клиенту | Пройдено | Нет |

## 3. Проверки API (OWASP API Security Top 10:2023)

| Риск API | Негативная проверка | Ожидаемый результат | Результат |
| :--- | :--- | :--- | :--- |
| **API1: BOLA (IDOR)** | Пользователь А открывает/редактирует/удаляет чужой приватный рецепт или управляет `RecipeAccess` | `403` | Пройдено |
| **API2: Сбои аутентификации** | Запрос без токена / с битым токеном; попытка `!broadcast` по WS без admin-JWT | `401` / игнорирование роли `admin` | Пройдено |
| **API3: Доступ к свойствам** | Передача `role_id: 3` при регистрации | Игнорируется схемой `UserCreate` | Пройдено |
| **API4: Неограниченное потребление** | Загрузка файла > 5 МБ; `?limit=100000` | `413` для файла / ограничение выборки | Пройдено |
| **API5: BFLA** | Обычный пользователь вызывает `/admin/users` или `/admin/stats` | `403` | Пройдено |

## 4. Веб-клиент: токены, CORS, заголовки (ZAP Baseline `2026-12-19`)

* **Хранение токенов:** Токен доступа хранится в `localStorage` (`auth.js`, `api.js`). Замечание **средней важности** для продакшена (риск снижен через `textContent`/`esc()` и `CSP`).
* **CORS:** В `main.py` заменён `*` на явный список разрешённых origin-адресов (`CORS_ORIGINS`).
* **Заголовки безопасности в `nginx.conf`:** Добавлены `server_tokens off`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `COOP`, `CORP`, `Content-Security-Policy` (`object-src 'none'`, `base-uri 'self'`, `form-action 'self'`, `frame-ancestors 'none'`).
* **Результаты сканирования ZAP Baseline (`http://host.docker.internal:8080`):**
  * **High:** `0`
  * **Medium (3):** `CSP: Wildcard Directive` (`img-src` с `https:` для внешних фото рецептов), `CSP: script-src unsafe-inline` (inline-скрипт в `verify-email.html`), `CSP: style-src unsafe-inline` (inline-стили в HTML).
  * **Low (2):** `Cross-Origin-Embedder-Policy Header Missing or Invalid` (не включается для совместимости с внешними изображениями и CDN Cropper.js), `Timestamp Disclosure - Unix` (`1556910103` — ложное срабатывание на ID фото в URL Unsplash).

## 5. Принятые риски

| Замечание | Важность | Обоснование |
| :--- | :--- | :--- |
| Токен JWT в `localStorage` | Средняя | Учебный SPA-клиент на статике без серверных сессий; XSS-риски минимизированы экранированием и `CSP` |
| Директивы `CSP` (`unsafe-inline`, `img-src https:`) и отсутствие `COEP` | Средняя / Низкая | Необходимы для работы inline-разметки вёрстки, `verify-email.html`, Cropper CDN и внешних фото рецептов |
| 6 уязвимостей `npm audit` (`vitest`/`vite`/`esbuild`) | Критическая (dev) | Затрагивают только инструменты локального тестирования; `node_modules` не попадает в Docker-образ Nginx (`npm audit --omit=dev`: 0 уязвимостей) |
| 51 High CVE в `debian 13.8` (`be-sbornik-backend`) | Высокая | Уязвимости системных утилит базового образа без патчей апстрима; контейнер запущен от непривилегированного `USER app`, SQLite не используется |
| 5 Critical / 9 High CVE в `nginx 1.28.3-r1` (`recipe-box-frontend`, Alpine 3.23.3) | Критическая / Высокая | После `apk upgrade --no-cache` все остальные системные пакеты обновлены (убрана 91 уязвимость); оставшиеся 14 относятся к самому пакету `nginx` в официальном образе `nginx:1.28-alpine`. Контейнер отдаёт только статику без БД и секретов |

## 6. Ссылки на артефакты
1. Матрица доступа: [access-matrix.md](./access-matrix.md)
2. Скрипт проверки: [security-check.sh](../../scripts/security-check.sh)
3. Лог проверок: [security-check.txt](./security-check.txt)
4. Отчет ZAP: [zap-baseline.html](./zap-baseline.html)