# Сборник рецептов — Backend

Серверная часть веб-платформы **«Сборник рецептов»** — сервиса для хранения, систематизации и поиска кулинарных рецептов с учётом пищевых ограничений.

Backend обеспечивает:
- регистрацию, подтверждение email и аутентификацию (JWT);
- разграничение ролей (Guest, User, Admin);
- CRUD-операции с рецептами и загрузку изображений/аватарок;
- поиск и фильтрацию;
- функцию исключения продукта (аллергии);
- избранное, список покупок и приватность рецептов;
- WebSocket-чат (поддержка, групповые рассылки и комментарии к рецептам в реальном времени).

## 🛠 Стек технологий

| Категория | Технология |
| :--- | :--- |
| **Язык** | Python 3.12 |
| **Фреймворк** | FastAPI |
| **ORM** | SQLAlchemy |
| **БД** | PostgreSQL 16 |
| **Аутентификация** | JWT (JSON Web Tokens) |
| **Real-time** | WebSockets (`uvicorn[standard]`, `websockets`) |
| **Контейнеризация** | Docker, Docker Compose |

## 🚀 Запуск

Для полноценной работы приложения сначала поднимите БД и бэкенд по [инструкции запуска бэкенда](#запуск-бэкенда). Затем запустите фронтенд по [инструкции из репозитория фронтенда](https://github.com/polinastah/recipe_box_front#запуск-фронтенда).

### Запуск бэкенда

Выполните следующие команды из корневой папки репозитория (`BE-Sbornik`):

1. Склонируйте репозиторий:
```bash
git clone https://github.com/Marsy-space/BE-Sbornik.git
cd BE-Sbornik
```
2. Создайте файл `.env` из примера и при необходимости замените `POSTGRES_PASSWORD` и `SECRET_KEY`:
```bash
cp .env.example .env
```
*(В Windows PowerShell: `Copy-Item .env.example .env`)*

3. Соберите и запустите контейнеры БД (`db`) и бэкенда (`backend`):
```bash
docker compose --project-directory . -f deploy/docker-compose.yml up --build -d
```
4. Проверьте статус контейнеров и работу API:
```bash
docker compose --project-directory . -f deploy/docker-compose.yml ps
```
Откройте в браузере Swagger UI: http://localhost:8000/docs

### Остановка и сохранение данных
* Остановить контейнеры (данные PostgreSQL сохраняются в Docker-томе `postgres_data` и восстанавливаются при следующем запуске):
```bash
docker compose --project-directory . -f deploy/docker-compose.yml down
```
* Полный сброс контейнеров вместе с томом базы данных:
```bash
docker compose --project-directory . -f deploy/docker-compose.yml down -v
```

## 📁 Структура проекта

| Папка | Содержимое |
| :--- | :--- |
| `app/` | Исходный код (API, модели, CRUD, схемы, WebSocket manager) |
| `docs/` | Документация проекта ([оглавление](./docs/README.md)) |
| `api/` | Контракт API (`openapi.yaml`) |
| `deploy/` | Docker Compose (`docker-compose.yml`) |
| `sql/` | SQL-скрипты |
| `static/` | Загруженные пользователями изображения и аватарки |
| `tests/` | Автотесты (`pytest`) |

## 🪪 Роли пользователей

### Guest (неавторизованный пользователь)
- просмотр общедоступных рецептов и комментариев к ним;
- поиск по ингредиентам и категориям;
- регистрация;
- подтверждение ознакомления с правилами.

### User (авторизованный пользователь)
- добавление, редактирование, удаление своих рецептов;
- загрузка фотографий и смена email/аватарки;
- поиск с исключением аллергенов;
- фильтрация по категориям и времени;
- сохранение в избранное и список покупок;
- настройка приватности рецептов;
- отправка комментариев в чате рецепта и обращений в поддержку.

### Admin (администратор)
- просмотр списка пользователей;
- контроль соблюдения авторских прав;
- просмотр статистики;
- блокировка пользователей;
- групповые рассылки всем онлайн-пользователям через WebSocket (`!broadcast`).

## 📊 Диаграммы

### Use Case Diagram

<img width="787" height="991" alt="UseCase-Sbornik-Retseptov" src="https://github.com/user-attachments/assets/f3327ca8-09d5-499a-b464-5f73413386f0" />

### ER Diagram (Схема базы данных)

<img width="1249" height="440" alt="ER-diagram" src="https://github.com/user-attachments/assets/f1a3aef8-d646-43cc-8e0d-1e521be57ecf" />

Основные сущности:
- **users** — пользователи (id, email, password_hash, username, role_id, avatar_url, is_verified, created_at);
- **recipes** — рецепты (id, author_id, title, description, image_url, category_id, cooking_time, is_private, created_at);
- **ingredients** — ингредиенты (id, name, unit);
- **recipe_ingredients** — связь рецептов и ингредиентов (recipe_id, ingredient_id, amount);
- **reviews** — отзывы и комментарии к рецептам (id, recipe_id, user_id, rating, comment, created_at);
- **favorites** — избранное (user_id, recipe_id);
- **categories** — категории блюд.

## 📌 Основные эндпоинты API

| Метод | Endpoint | Описание |
|-------|----------|----------|
| POST | `/auth/register` | Регистрация |
| POST | `/auth/login` | Вход (получение JWT) |
| GET | `/auth/me` | Данные текущего пользователя |
| GET | `/recipes/` | Список рецептов (фильтры, поиск) |
| GET | `/recipes/{recipe_id}` | Рецепт по ID |
| POST | `/recipes/` | Создать рецепт |
| PUT | `/recipes/{recipe_id}` | Обновить рецепт |
| DELETE | `/recipes/{recipe_id}` | Удалить рецепт |
| GET | `/recipes/{recipe_id}/comments` | История комментариев к рецепту |
| POST | `/recipes/search-by-ingredients` | Поиск рецептов по ингредиентам |
| WS | `/ws/chat/{user_id}` | Чат поддержки и групповых рассылок |
| WS | `/ws/recipe/{recipe_id}/chat/{user_id}` | Многопользовательский чат комментариев рецепта |
| GET | `/admin/users` | Список пользователей (Admin) |

*Полное описание всех HTTP-эндпоинтов и форматов данных доступно в файле [openapi.yaml](./api/openapi.yaml) и в Swagger UI при запущенном сервере.*

### API по ролям пользователей

#### Guest (неавторизованный пользователь)
- `POST /auth/register` — регистрация нового пользователя
- `POST /auth/login` — вход и получение JWT-токена
- `GET /recipes/` — просмотр каталога публичных рецептов (`is_private == false`) с фильтрацией, поиском и сортировкой
- `GET /recipes/{recipe_id}` — просмотр публичного рецепта по ID (для приватных возвращает `403`)
- `GET /recipes/{recipe_id}/comments` — просмотр комментариев к рецепту
- `POST /recipes/search-by-ingredients` — поиск рецептов по списку ингредиентов

#### User (авторизованный пользователь)
- Все возможности `Guest`, а также:
- `GET /auth/me` — получение профиля текущего пользователя
- `POST /recipes/` — создание рецепта (с ингредиентами, шагами, категорией и флагом приватности `is_private`)
- `PUT /recipes/{recipe_id}` — редактирование своего рецепта и синхронизация ингредиентов/шагов
- `DELETE /recipes/{recipe_id}` — удаление своего рецепта
- Доступ к приватным рецептам — автор или пользователи с выданным доступом (`RecipeAccess`)
- `GET /recipes/` с токеном — дополнительно возвращает признак избранного (`is_favorite`) для текущего пользователя
- `WS /ws/chat/{user_id}` — чат поддержки (`!support ...`)
- `WS /ws/recipe/{recipe_id}/chat/{user_id}` — чат комментариев к рецепту в реальном времени

#### Admin (администратор)
- Все возможности `User`, а также доступ ко всем рецептам (включая приватные) и административным операциям:
- `GET /admin/users` — получение списка пользователей
- `GET /admin/stats` — получение статистики платформы
- `PATCH /admin/users/{user_id}/role` — изменение роли пользователя
- `WS /ws/chat/{user_id}` — приём обращений в поддержку и групповые рассылки (`!broadcast`)

### Фильтрация, поиск и сложные выборки (`GET /recipes/` и поиск по ингредиентам)
- `category_id` — фильтрация по одной или нескольким категориям
- `min_cooking_time`, `max_cooking_time` — фильтрация по диапазону времени приготовления
- `search` — регистронезависимый поиск по названию рецепта
- `exclude_allergens` — исключение рецептов с ингредиентами по ключевым словам аллергенов (`ALLERGEN_KEYWORDS`)
- `sort` — сортировка (`popular`, `time`, `new`)
- `POST /recipes/search-by-ingredients` — подбор рецептов по ингредиентам (включая режим строгого совпадения всех указанных ингредиентов)

### Расширенный полнотекстовый поиск и фильтрация (`GET /recipes/`)
- `search` — полнотекстовый поиск по названию (`title`), описанию (`description`), ингредиентам (`ingredients`) и шагам приготовления (`steps`), а также поддержка числовых запросов по времени приготовления (`cooking_time`) и калориям (`calories`), включая форматы вида `30 мин` и `250 ккал`.
- `author_id`, `author_name` — фильтрация по ID или имени автора рецепта.
- `date_from`, `date_to` — фильтрация по диапазону даты и времени создания рецепта (`created_at`).
- `category_id` — фильтрация по одной или нескольким категориям.
- `min_cooking_time`, `max_cooking_time` — фильтрация по диапазону времени приготовления.
- `exclude_allergens` — исключение рецептов, содержащих ингредиенты выбранных групп аллергенов (`ALLERGEN_KEYWORDS`).
- `sort` — сортировка результатов (`popular`, `time`, `new` / `date_desc`, `date_asc`, `title`).
- `POST /recipes/search-by-ingredients` — подбор рецептов по списку ингредиентов (включая режим строгого совпадения всех указанных ингредиентов).

## 📚 Документация и правила
- [Оглавление всей документации проекта](./docs/README.md)
- [Контракт API (OpenAPI)](./api/openapi.yaml)
- [Правила работы с репозиторием (CONTRIBUTING)](./CONTRIBUTING.md)

## ✅ Запуск тестов
Локальный запуск (если настроено виртуальное окружение):
```bash
pytest tests/ -v
```
Запуск тестов внутри Docker-контейнера:
```bash
docker compose --project-directory . -f deploy/docker-compose.yml exec backend pytest tests/ -v
```

## 👥 Команда проекта
* Морозова Ксения (Product Owner, Technical Writer, BE)
* Стахейко Полина (Тим-лид, Testing, FE)
* Борозна Диана (DevOps, FE)
* Шугар Валерия (UI, BE)
