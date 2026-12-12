-- 0. ПОДГОТОВКА БД (Аллергены)
-- Если колонки is_allergen еще нет, добавляем (в PostgreSQL можно использовать IF NOT EXISTS)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'ingredients' AND COLUMN_NAME = 'is_allergen') THEN
        ALTER TABLE ingredients ADD COLUMN is_allergen BOOLEAN DEFAULT FALSE NOT NULL;
    END IF;
END $$;

-- 1. ОЧИСТКА ТАБЛИЦ
TRUNCATE TABLE steps, recipe_ingredients, recipe_access, reviews, favorites, shopping_list, recipes, users, roles, ingredients, categories RESTART IDENTITY CASCADE;

-- 2. СПРАВОЧНИКИ

-- Роли
INSERT INTO roles (id, name, description) VALUES 
(1, 'Guest', 'Неавторизованный пользователь'),
(2, 'User', 'Авторизованный пользователь'),
(3, 'Admin', 'Администратор системы');

-- Категории (с локальными путями!)
INSERT INTO categories (id, name, description, image_url) VALUES 
(1, 'Супы', 'Первые блюда', '/static/categories/soups.jpg'),
(2, 'Салаты', 'Холодные закуски', '/static/categories/salads.jpg'),
(3, 'Десерты', 'Сладкое', '/static/categories/desserts.jpg'),
(4, 'Выпечка', 'Хлебобулочные изделия', '/static/categories/bakery.jpg'),
(5, 'Завтраки', 'Утренняя еда', '/static/categories/breakfasts.webp'),
(6, 'Обеды', 'Дневная еда', '/static/categories/lunches.jpg');

-- Ингредиенты (все 29 штук с флагом аллергена)
INSERT INTO ingredients (id, name, unit, is_allergen) VALUES 
(1, 'Картофель', 'гр', false),
(2, 'Морковь', 'гр', false),
(3, 'Соль', 'гр', false),
(4, 'Свекла', 'гр', false),
(5, 'Мясо', 'гр', false),
(6, 'Филе лосося', 'гр', false),
(7, 'Оливковое масло', 'мл', false),
(8, 'Лимон', 'гр', false),
(9, 'Тимьян', 'гр', false),
(10, 'Розмарин', 'гр', false),
(11, 'Чеснок', 'гр', false),
(12, 'Перец черный', 'гр', false),
(13, 'Говядина', 'гр', false),
(14, 'Капуста белокочанная', 'гр', false),
(15, 'Лук репчатый', 'гр', false),
(16, 'Томатная паста', 'гр', false),
(17, 'Мед', 'гр', false),
(18, 'Сливочное масло', 'гр', true),
(19, 'Сахар', 'гр', false),
(20, 'Яйцо куриное', 'шт', true),
(21, 'Мука пшеничная', 'гр', true),
(22, 'Сода', 'гр', false),
(23, 'Сметана 25%', 'гр', true),
(24, 'Сахарная пудра', 'гр', false),
(25, 'Творог 9%', 'гр', false),
(26, 'Манная крупа', 'гр', true),
(27, 'Яйцо', 'шт', true),
(28, 'Изюм светлый', 'гр', false),
(29, 'Сметана', 'гр', false);

-- 3. ПОЛЬЗОВАТЕЛИ
INSERT INTO users (id, username, email, password_hash, avatar_url, allergens, role_id) VALUES 
(1, 'test_user', 'test@example.com', 'hashed_password_1', '/static/uploads/avatar_5_2f7dea474072463b85ca18be8db9729a.jpg', '{"gluten", "lactose"}', 2),
(2, 'chef_anna', 'anna@example.com', 'hashed_password_2', '/static/uploads/avatar_2_0a4a12cb4db94096b6fbff130d4a1e5c.jpg', '{}', 2),
(3, 'foodie_max', 'max@example.com', 'hashed_password_3', '/static/uploads/avatar_4_c57cd95a6ca44e23b5de77dac51d32c7.jpg', '{"nuts"}', 2),
(4, 'admin', 'admin@example.com', 'hashed_password_4', NULL, '{}', 3); -- СРАЗУ ДАЕМ РОЛЬ АДМИНА (3)

SELECT setval('users_id_seq', (SELECT MAX(id) FROM users));

-- 4. РЕЦЕПТЫ
INSERT INTO recipes (id, title, description, cooking_time, servings, calories, author_id, category_id, image_url, is_private, created_at) VALUES 
(1, 'Классические пышные сырники', 'Идеальные сырники с хрустящей корочкой и кремовой серединкой. Минимум муки и максимум творога.', 30, 2, 290, 2, 5, '/static/uploads/syrniky_pink.jpg', false, NOW() - INTERVAL '1 day'),
(2, 'Тестовый суп', 'Нежный диетический рецепт на миндальной и рисовой муке со спелыми лесными ягодами.', 30, 2, 180, 1, 1, '/static/uploads/test_soup.png', true, NOW() - INTERVAL '2 days'),
(3, 'Запеченные сырники в духовке', 'Готовятся без лишнего масла на пергаменте: получаются воздушными, как творожное суфле.', 30, 2, 220, 1, 5, '/static/uploads/syrniki-in-oven.jpg', false, NOW() - INTERVAL '3 days'),
(4, 'Запеченный лосось в травах', 'Нежное филе с хрустящей корочкой, ароматом тимьяна, розмарина и свежего лимона.', 30, 2, 450, 1, 6, '/static/uploads/tuna.jpg', false, NOW() - INTERVAL '4 days'),
(5, 'Классический русский борщ', 'Наваристый традиционный борщ на говяжьем бульоне со сладкой свеклой и чесноком.', 30, 2, 320, 1, 1, '/static/uploads/borshch.jpeg', false, NOW() - INTERVAL '5 days'),
(6, 'Медовик по бабушкиному рецепту', 'Тающие во рту тонкие медовые коржи с нежнейшим кремом из домашней сметаны.', 30, 2, 480, 1, 3, '/static/uploads/medowik.webp', false, NOW() - INTERVAL '6 days')
(7, "Пельмешки", "Любимые пельмещки", 14, 2, 52, 2, '/static/uploads/0ccc9d3ca6254b93a75d2bd820c26378.jpg', false, '2026-12-11 20:55:00.306585');

SELECT setval('recipes_id_seq', (SELECT MAX(id) FROM recipes));

-- 5. СВЯЗУЮЩИЕ ТАБЛИЦЫ (Ингредиенты)
-- Используем INSERT ... SELECT, чтобы не зависеть от жестких ID
INSERT INTO recipe_ingredients (recipe_id, ingredient_id, amount)
SELECT 1, id, 400 FROM ingredients WHERE name = 'Творог 9%'
UNION ALL SELECT 1, id, 1 FROM ingredients WHERE name = 'Яйцо куриное'
UNION ALL SELECT 1, id, 50 FROM ingredients WHERE name = 'Мука пшеничная'
UNION ALL SELECT 1, id, 20 FROM ingredients WHERE name = 'Сахар';

INSERT INTO recipe_ingredients (recipe_id, ingredient_id, amount)
SELECT 4, id, 500 FROM ingredients WHERE name = 'Филе лосося'
UNION ALL SELECT 4, id, 30 FROM ingredients WHERE name = 'Оливковое масло'
UNION ALL SELECT 4, id, 50 FROM ingredients WHERE name = 'Лимон'
UNION ALL SELECT 4, id, 5 FROM ingredients WHERE name = 'Соль';

INSERT INTO recipe_ingredients (recipe_id, ingredient_id, amount)
SELECT 5, id, 600 FROM ingredients WHERE name = 'Говядина'
UNION ALL SELECT 5, id, 300 FROM ingredients WHERE name = 'Свекла'
UNION ALL SELECT 5, id, 400 FROM ingredients WHERE name = 'Картофель'
UNION ALL SELECT 5, id, 150 FROM ingredients WHERE name = 'Морковь'
UNION ALL SELECT 5, id, 150 FROM ingredients WHERE name = 'Лук репчатый';

INSERT INTO recipe_ingredients (recipe_id, ingredient_id, amount)
SELECT 6, id, 150 FROM ingredients WHERE name = 'Мед'
UNION ALL SELECT 6, id, 100 FROM ingredients WHERE name = 'Сливочное масло'
UNION ALL SELECT 6, id, 200 FROM ingredients WHERE name = 'Сахар'
UNION ALL SELECT 6, id, 150 FROM ingredients WHERE name = 'Яйцо куриное'
UNION ALL SELECT 6, id, 450 FROM ingredients WHERE name = 'Мука пшеничная'
UNION ALL SELECT 6, id, 600 FROM ingredients WHERE name = 'Сметана 25%';

-- 6. ШАГИ ПРИГОТОВЛЕНИЯ
INSERT INTO steps (recipe_id, step_number, description) VALUES 
-- Сырники (id=1)
(1, 1, 'Выложите творог в глубокую миску. Разомните его вилкой до получения однородной консистенции без крупных комочков. Добавьте яйцо и сахар.'),
(1, 2, 'Сформируйте из творожной массы небольшие аккуратные шарики. Обваляйте каждый шарик в муке, стряхните излишки и слегка приплюсните.'),
(1, 3, 'Разогрейте растительное масло на сковороде с толстым дном. Выложите сырники и обжаривайте на среднем огне по 3-4 минуты с каждой стороны.'),
(1, 4, 'Убавьте огонь до минимума, накройте сковороду крышкой и томите сырники еще 2 минуты, чтобы они полностью пропеклись внутри.'),
-- Тестовый суп (id=2)
(2, 1, 'Подготовьте большую кастрюлю, налейте в нее много воды. Промойте и нарежьте овощи, затем поместите все ингредиенты в кастрюлю с водой.'),
(2, 2, 'Доведите до кипения, далее варите на медленном огне до готовности (примерно 30 минут).'),
-- Сырники в духовке (id=3)
(3, 1, 'Смешайте творог, яйца, манку и промытый изюм. Оставьте на 10 минут, чтобы манка набухла.'),
(3, 2, 'Сформируйте сырники и выложите их на противень, застеленный пергаментом.'),
(3, 3, 'Смажьте верхушки сметаной и отправьте в разогретую до 180°C духовку на 20-25 минут до золотистой корочки.'),
-- Лосось (id=4)
(4, 1, 'Промойте филе лосося, обсушите бумажным полотенцем, натрите солью, перцем и сбрызните свежевыжатым лимонным соком.'),
(4, 2, 'Смешайте оливковое масло с измельченным чесноком, веточками свежего тимьяна и розмарина. Смажьте этой ароматной смесью рыбу со всех сторон.'),
(4, 3, 'Выложите лосось на противень, застеленный пергаментом, и запекайте в разогретой до 190°C духовке 15–20 минут до румяной корочки.'),
-- Борщ (id=5)
(5, 1, 'Сварите говяжьи ребра до готовности (около 1.5 часов), периодически снимая пену.'),
(5, 2, 'Добавьте в бульон нарезанный картофель и варите 10 минут.'),
(5, 3, 'На сковороде обжарьте лук, морковь и свеклу с томатной пастой.'),
(5, 4, 'Добавьте зажарку в бульон, затем капусту и варите до готовности. В конце добавьте чеснок и зелень.'),
-- Медовик (id=6)
(6, 1, 'На водяной бане растопите сливочное масло, мед и сахар до однородности. Добавьте соду, перемешайте до появления пышной пены.'),
(6, 2, 'В слегка остывшую массу вбейте яйца, затем постепенно введите просеянную муку и замесите мягкое, эластичное тесто. Разделите на части.'),
(6, 3, 'Тонко раскатайте каждый кусок теста, наколите вилкой и выпекайте коржи при 180°C по 3-4 минуты до золотистого цвета. Обрежьте края по форме.'),
(6, 4, 'Взбейте холодную жирную сметану с сахарной пудрой до пышности. Обильно промажьте остывшие коржи кремом, обсыпьте торт крошкой.');

-- 7. ИЗБРАННОЕ, ОТЗЫВЫ, ДОСТУПЫ
INSERT INTO favorites (user_id, recipe_id) VALUES 
(2, 2), (2, 6), (1, 6);

INSERT INTO reviews (recipe_id, user_id, rating, comment) VALUES 
(1, 4, 5, 'Вопросов нет, все идеально!'),
(2, 1, 5, 'Коммент сырники'),
(3, 2, 5, 'Коммент сыр запеч в дух'),
(5, 3, 5, 'Борщ'),
(6, 2, 5, 'Медовик');

INSERT INTO recipe_access (recipe_id, user_id) VALUES 
(2, 3);