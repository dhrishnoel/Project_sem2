"""Part 5 of the enhancement: ADDITIVE changes only (nothing is removed or rewritten).

* UserProfile : height, weight, fitness goal, activity level, cycle-tracking preference
* HealthRecord: optional daily weight
* New tables  : MenstrualCycle, MenstrualSymptom, TrackerCategory, Announcement, AdminAuditLog
"""
import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('tracker', '0006_create_role_groups'),
    ]

    operations = [
        # ---------------- existing tables: new optional columns ----------------
        migrations.AddField(
            model_name='userprofile', name='height_cm',
            field=models.PositiveSmallIntegerField(blank=True, null=True, verbose_name='Height (cm)',
                validators=[django.core.validators.MinValueValidator(50), django.core.validators.MaxValueValidator(250)]),
        ),
        migrations.AddField(
            model_name='userprofile', name='weight_kg',
            field=models.FloatField(blank=True, null=True, verbose_name='Weight (kg)',
                help_text='Your starting / current weight. Daily weigh-ins go in the daily log.',
                validators=[django.core.validators.MinValueValidator(20), django.core.validators.MaxValueValidator(400)]),
        ),
        migrations.AddField(
            model_name='userprofile', name='fitness_goal',
            field=models.CharField(blank=True, max_length=20, choices=[
                ('lose_weight', 'Lose weight'), ('maintain', 'Maintain weight'),
                ('build_muscle', 'Build muscle / strength'), ('improve_fitness', 'Improve fitness and stamina'),
                ('general_health', 'General health and wellbeing')]),
        ),
        migrations.AddField(
            model_name='userprofile', name='activity_level',
            field=models.CharField(blank=True, max_length=20, choices=[
                ('sedentary', 'Sedentary (little or no exercise)'), ('light', 'Lightly active (1-3 days/week)'),
                ('moderate', 'Moderately active (3-5 days/week)'), ('active', 'Very active (6-7 days/week)')]),
        ),
        migrations.AddField(
            model_name='userprofile', name='track_menstrual_cycle',
            field=models.BooleanField(default=False, verbose_name='Track my menstrual cycle',
                help_text='Optional. Turn this on only if it is relevant to you. You can turn it off at any time.'),
        ),
        migrations.AddField(
            model_name='userprofile', name='avg_cycle_length',
            field=models.PositiveSmallIntegerField(default=28, verbose_name='Average cycle length (days)',
                validators=[django.core.validators.MinValueValidator(15), django.core.validators.MaxValueValidator(60)]),
        ),
        migrations.AddField(
            model_name='userprofile', name='avg_period_length',
            field=models.PositiveSmallIntegerField(default=5, verbose_name='Average period length (days)',
                validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(14)]),
        ),
        migrations.AddField(
            model_name='userprofile', name='onboarding_completed',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='healthrecord', name='weight_kg',
            field=models.FloatField(blank=True, null=True, verbose_name='Weight (kg)',
                validators=[django.core.validators.MinValueValidator(20), django.core.validators.MaxValueValidator(400)]),
        ),

        # ---------------- new tables ----------------
        migrations.CreateModel(
            name='MenstrualCycle',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('period_start', models.DateField()),
                ('period_end', models.DateField(blank=True, null=True)),
                ('notes', models.CharField(blank=True, max_length=200)),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='cycles', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-period_start']},
        ),
        migrations.AddConstraint(
            model_name='menstrualcycle',
            constraint=models.UniqueConstraint(fields=('user', 'period_start'), name='one_cycle_per_user_start_date',
                violation_error_message='You already logged a period starting on that date.'),
        ),
        migrations.CreateModel(
            name='MenstrualSymptom',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('date', models.DateField()),
                ('symptom', models.CharField(max_length=20, choices=[
                    ('cramps', 'Cramps'), ('headache', 'Headache'), ('fatigue', 'Fatigue'), ('bloating', 'Bloating'),
                    ('mood_changes', 'Mood changes'), ('back_pain', 'Back pain'), ('nausea', 'Nausea'), ('other', 'Other')])),
                ('severity', models.PositiveSmallIntegerField(default=1, choices=[(1, 'Mild'), (2, 'Moderate'), (3, 'Severe')])),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='cycle_symptoms', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-date', 'symptom']},
        ),
        migrations.AddConstraint(
            model_name='menstrualsymptom',
            constraint=models.UniqueConstraint(fields=('user', 'date', 'symptom'), name='one_symptom_per_user_day',
                violation_error_message='You already logged that symptom for that date.'),
        ),
        migrations.CreateModel(
            name='TrackerCategory',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=60, unique=True)),
                ('slug', models.SlugField(max_length=70, unique=True)),
                ('description', models.CharField(blank=True, max_length=200)),
                ('is_active', models.BooleanField(default=True)),
                ('is_system', models.BooleanField(default=False, help_text='Built-in category: cannot be deleted, only deactivated.')),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now, editable=False)),
            ],
            options={'verbose_name_plural': 'tracker categories', 'ordering': ['name']},
        ),
        migrations.CreateModel(
            name='Announcement',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=120)),
                ('message', models.TextField(max_length=1000)),
                ('level', models.CharField(default='info', max_length=10, choices=[
                    ('info', 'Information'), ('success', 'Good news'), ('warning', 'Important')])),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='announcements', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-created_at']},
        ),
        migrations.CreateModel(
            name='AdminAuditLog',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('action', models.CharField(max_length=40)),
                ('detail', models.CharField(blank=True, max_length=250)),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ('admin', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='audit_entries', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-created_at', '-id']},
        ),
    ]
