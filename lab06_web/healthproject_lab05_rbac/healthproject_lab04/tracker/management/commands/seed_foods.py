"""Load or refresh the standardized food nutrition catalog into FoodItem."""
from django.core.management.base import BaseCommand

from tracker.food_data import FOOD_CATALOG
from tracker.models import FoodItem


class Command(BaseCommand):
    help = 'Seed or update the standardized food nutrition database (per 100 g).'

    def handle(self, *args, **options):
        created_count = 0
        updated_count = 0
        for (name, category, kcal, protein, carbs, fat, fiber,
             serving_label, serving_grams, is_processed, tags, aliases) in FOOD_CATALOG:
            _, created = FoodItem.objects.update_or_create(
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
            if created:
                created_count += 1
            else:
                updated_count += 1
        self.stdout.write(self.style.SUCCESS(
            f'Food catalog synced: {created_count} added, {updated_count} updated ({FoodItem.objects.count()} total).'
        ))
