from app.crud import recipe as crud_recipe
from app.crud import recipe_access as crud_access
from app.crud import user as crud_user
from app.models.recipe import Category, Ingredient
from app.schemas.recipe import RecipeCreate, RecipeIngredientInput, RecipeUpdate
from app.schemas.user import UserCreate


def _make_user(db_session, email: str, username: str):
    return crud_user.create_user(
        db_session,
        UserCreate(email=email, password="password123", username=username),
    )


def test_create_and_get_recipe_with_ingredients(db_session):
    author = _make_user(db_session, "author@test.com", "Author")
    category = Category(name="Супы", description="Горячие блюда")
    ing = Ingredient(name="Свёкла", unit="гр", is_allergen=False)
    db_session.add_all([category, ing])
    db_session.commit()
    db_session.refresh(category)
    db_session.refresh(ing)

    payload = RecipeCreate(
        title="Борщ",
        description="Классический",
        cooking_time=60,
        servings=4,
        category_id=category.id,
        ingredients=[RecipeIngredientInput(ingredient_id=ing.id, amount=200)],
    )
    created = crud_recipe.create_recipe(db_session, payload, author_id=author.id)
    assert created.id is not None
    assert created.title == "Борщ"
    assert created.author_id == author.id
    assert len(created.ingredients) == 1

    fetched = crud_recipe.get_recipe(db_session, created.id)
    assert fetched is not None
    assert fetched.title == "Борщ"


def test_list_recipes_filtering_and_allergens(db_session):
    author = _make_user(db_session, "filter_author@test.com", "FilterAuthor")
    cat_fast = Category(name="Быстро", description="До 30 мин")
    cat_long = Category(name="Долго", description="От 60 мин")
    flour = Ingredient(name="Пшеничная мука", unit="гр", is_allergen=True)
    rice = Ingredient(name="Рис", unit="гр", is_allergen=False)
    db_session.add_all([cat_fast, cat_long, flour, rice])
    db_session.commit()
    for obj in (cat_fast, cat_long, flour, rice):
        db_session.refresh(obj)

    crud_recipe.create_recipe(
        db_session,
        RecipeCreate(
            title="Оладьи",
            cooking_time=20,
            category_id=cat_fast.id,
            ingredients=[RecipeIngredientInput(ingredient_id=flour.id, amount=150)],
        ),
        author_id=author.id,
    )
    crud_recipe.create_recipe(
        db_session,
        RecipeCreate(
            title="Плов",
            cooking_time=75,
            category_id=cat_long.id,
            ingredients=[RecipeIngredientInput(ingredient_id=rice.id, amount=250)],
        ),
        author_id=author.id,
    )

    only_fast = crud_recipe.list_recipes(db_session, max_cooking_time=30)
    assert [r.title for r in only_fast] == ["Оладьи"]

    gluten_free = crud_recipe.list_recipes(db_session, exclude_allergens=["gluten"])
    assert [r.title for r in gluten_free] == ["Плов"]


def test_update_and_delete_recipe_permissions(db_session):
    author = _make_user(db_session, "owner@test.com", "Owner")
    other = _make_user(db_session, "stranger@test.com", "Stranger")

    created = crud_recipe.create_recipe(
        db_session,
        RecipeCreate(title="Сырники", cooking_time=20, servings=2),
        author_id=author.id,
    )

    assert crud_recipe.update_recipe(
        db_session, created.id, RecipeUpdate(title="Хак"), actor_id=other.id, actor_role_id=2
    ) is None

    updated = crud_recipe.update_recipe(
        db_session,
        created.id,
        RecipeUpdate(title="Пышные сырники"),
        actor_id=author.id,
        actor_role_id=2,
    )
    assert updated is not None
    assert updated.title == "Пышные сырники"

    assert crud_recipe.delete_recipe(db_session, created.id, actor_id=other.id, actor_role_id=2) is False
    assert crud_recipe.delete_recipe(db_session, created.id, actor_id=author.id, actor_role_id=2) is True
    assert crud_recipe.get_recipe(db_session, created.id) is None


def test_private_recipe_access_control(db_session):
    author = _make_user(db_session, "chef@test.com", "Chef")
    guest_user = _make_user(db_session, "guest_user@test.com", "GuestUser")

    recipe = crud_recipe.create_recipe(
        db_session,
        RecipeCreate(title="Секретный соус", cooking_time=15, servings=1),
        author_id=author.id,
    )
    crud_recipe.set_privacy(db_session, recipe.id, author_id=author.id, is_private=True)

    assert crud_recipe.can_view_recipe(db_session, recipe, None, None) is False
    assert crud_recipe.can_view_recipe(db_session, recipe, guest_user.id, 2) is False
    assert crud_recipe.can_view_recipe(db_session, recipe, author.id, 2) is True
    assert crud_recipe.can_view_recipe(db_session, recipe, guest_user.id, 3) is True

    granted = crud_access.grant_access(db_session, recipe.id, author.id, guest_user.id)
    assert granted is not None
    assert crud_recipe.can_view_recipe(db_session, recipe, guest_user.id, 2) is True

    assert crud_access.revoke_access(db_session, recipe.id, author.id, guest_user.id) is True
    assert crud_recipe.can_view_recipe(db_session, recipe, guest_user.id, 2) is False