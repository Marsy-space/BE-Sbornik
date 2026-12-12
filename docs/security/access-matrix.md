# Матрица доступа (Access Matrix)

**Проект:** Сборник рецептов
**Дата проверки:** 2026-12-12
**Версия API:** 1.0.0

## Условные обозначения
* **Guest** — неавторизованный пользователь (без токена).
* **User (свой)** — авторизованный пользователь, обращающийся к своему объекту.
* **User (чужой)** — авторизованный пользователь, обращающийся к объекту другого пользователя.
* **Admin** — пользователь с ролью администратора (role_id = 3).
* **Да** — доступ разрешен.
* **Нет** — доступ запрещен (ожидается 401 или 403).
* **Только свои** — доступ разрешен только к объектам, принадлежащим текущему пользователю (иначе 403 или 404).

| Операция (эндпоинт) | Метод | Guest | User (свой) | User (чужой) | Admin | Тест |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `/auth/register` | POST | Да | Да | Да | Да | `test_register` |
| `/auth/login` | POST | Да | Да | Да | Да | `test_login` |
| `/auth/me` | GET | Нет (401) | Да | Да | Да | `test_me_unauthorized`, `test_me_authorized` |
| `/recipes/` | GET | Да | Да | Да | Да | `test_get_recipes_public` |
| `/recipes/` | POST | Нет (401) | Да | Да | Да | `test_create_recipe_unauthorized` |
| `/recipes/{id}` | GET | Нет (401) | Да | Да | Да | `test_get_recipe_unauthorized` |
| `/recipes/{id}` | PUT | Нет (401) | Да | **Нет (403/404)** | Да | `test_update_foreign_recipe_forbidden` |
| `/recipes/{id}` | DELETE | Нет (401) | Да | **Нет (403/404)** | Да | `test_delete_foreign_recipe_forbidden` |
| `/favorites/` | GET | Нет (401) | Да | Только свои | Да | `test_get_my_favorites` |
| `/favorites/{id}` | POST | Нет (401) | Да | Да | Да | `test_add_favorite` |
| `/favorites/{id}` | DELETE | Нет (401) | Да | Только свои | Да | `test_remove_favorite` |
| `/admin/users` | GET | Нет (401) | Нет (403) | Нет (403) | Да | `test_admin_get_users_forbidden` |
| `/admin/users/{id}/block` | PATCH | Нет (401) | Нет (403) | Нет (403) | Да | `test_admin_block_user_forbidden` |
| `/admin/stats` | GET | Нет (401) | Нет (403) | Нет (403) | Да | `test_admin_stats_forbidden` |
| `/upload/image` | POST | Нет (401) | Да | Да | Да | `test_upload_image_unauthorized` |
| `/recipes/{id}/reviews` | POST | Нет (401) | Да | Да | Да | `test_add_review` |
| `/recipes/search-by-ingredients` | POST | Да | Да | Да | Да | `test_search_by_ingredients_public` |
| `/shopping-list` | GET | Нет (401) | Да | Только свои | Да | `test_get_shopping_list` |
| `/shopping-list/add-recipe/{id}` | POST | Нет (401) | Да | Да | Да | `test_add_to_shopping_list` |
| `/categories` | GET | Да | Да | Да | Да | `test_get_categories_public` |
| `/categories` | POST | Нет (401) | Нет (403) | Нет (403) | Да | `test_create_category_forbidden` |
| `/ingredients` | GET | Да | Да | Да | Да | `test_get_ingredients_public` |
| `/ingredients` | POST | Нет (401) | Нет (403) | Нет (403) | Да | `test_create_ingredient_forbidden` |