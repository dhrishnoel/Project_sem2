from django.db import migrations

from tracker.food_data import FOOD_CATALOG


def seed_foods(apps, schema_editor):
    FoodItem = apps.get_model('tracker', 'FoodItem')
    for (name, category, kcal, protein, carbs, fat, fiber,
         serving_label, serving_grams, is_processed, tags, aliases) in FOOD_CATALOG:
        FoodItem.objects.update_or_create(
            name=name,
            defaults={
                'category': category,
                'calories_per_100g': kcal,
                'protein_per_100g': protein,
                'carbs_per_100g': carbs,
                'fat_per_100g': fat,
                'fiber_per_100g': fiber,
                'serving_label': serving_label,
                'serving_grams': serving_grams,
                'is_processed': is_processed,
                'nutrient_tags': tags,
                'aliases': aliases,
            },
        )


class Migration(migrations.Migration):
    dependencies = [
        ('tracker', '0009_food_database_and_meal_items'),
    ]

    operations = [
        migrations.RunPython(seed_foods, migrations.RunPython.noop),
    ]
