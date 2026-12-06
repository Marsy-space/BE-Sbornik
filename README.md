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
