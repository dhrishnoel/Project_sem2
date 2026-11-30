from django.db import migrations

DEFAULTS = [
    ('Fitness', 'fitness', 'Workouts, exercise minutes and calories burned.'),
    ('Nutrition', 'nutrition', 'Meals, calories and macronutrients.'),
    ('Hydration', 'hydration', 'Daily water intake.'),
    ('Sleep', 'sleep', 'Sleep duration.'),
    ('Weight', 'weight', 'Body-weight tracking.'),
    ('Menstrual Tracking', 'menstrual-tracking', 'Optional cycle tracking (opt-in per user). Switching it off hides the feature for everyone.'),
]


def seed(apps, schema_editor):
    Category = apps.get_model('tracker', 'TrackerCategory')
    for name, slug, desc in DEFAULTS:
        Category.objects.get_or_create(slug=slug, defaults={'name': name, 'description': desc, 'is_system': True})


class Migration(migrations.Migration):
    dependencies = [('tracker', '0007_health_profile_cycle_admin_tools')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
