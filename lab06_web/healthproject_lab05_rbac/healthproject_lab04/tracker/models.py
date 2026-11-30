from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class UserProfile(models.Model):

    class Gender(models.TextChoices):
        FEMALE = 'female', 'Female'
        MALE = 'male', 'Male'
        NON_BINARY = 'non_binary', 'Non-binary'
        PREFER_NOT_TO_SAY = 'prefer_not_to_say', 'Prefer not to say'

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile'
    )

    full_name = models.CharField(max_length=150)
    # age / gender are optional now so a profile can be auto-created the first
    # time a user opens their dashboard (the user fills them in later).
    age = models.PositiveSmallIntegerField(
        null=True, blank=True,
        validators=[MinValueValidator(5), MaxValueValidator(120)],
    )
    gender = models.CharField(
        max_length=20,
        choices=Gender.choices,
        blank=True,
    )

    # ---- Health profile / preferences (Part 1: onboarding) ----
    class ActivityLevel(models.TextChoices):
        SEDENTARY = 'sedentary', 'Sedentary (little or no exercise)'
        LIGHT = 'light', 'Lightly active (1-3 days/week)'
        MODERATE = 'moderate', 'Moderately active (3-5 days/week)'
        ACTIVE = 'active', 'Very active (6-7 days/week)'

    class FitnessGoal(models.TextChoices):
        LOSE_WEIGHT = 'lose_weight', 'Lose weight'
        MAINTAIN = 'maintain', 'Maintain weight'
        BUILD_MUSCLE = 'build_muscle', 'Build muscle / strength'
        IMPROVE_FITNESS = 'improve_fitness', 'Improve fitness and stamina'
        GENERAL_HEALTH = 'general_health', 'General health and wellbeing'

    height_cm = models.PositiveSmallIntegerField(
        'Height (cm)', null=True, blank=True,
        validators=[MinValueValidator(50), MaxValueValidator(250)])
    weight_kg = models.FloatField(
        'Weight (kg)', null=True, blank=True,
        validators=[MinValueValidator(20), MaxValueValidator(400)],
        help_text='Your starting / current weight. Daily weigh-ins go in the daily log.')
    fitness_goal = models.CharField(max_length=20, choices=FitnessGoal.choices, blank=True)
    activity_level = models.CharField(max_length=20, choices=ActivityLevel.choices, blank=True)

    # Menstrual cycle tracking is OPT-IN for everybody, whatever their gender.
    track_menstrual_cycle = models.BooleanField(
        'Track my menstrual cycle', default=False,
        help_text='Optional. Turn this on only if it is relevant to you. You can turn it off at any time.')
    avg_cycle_length = models.PositiveSmallIntegerField(
        'Average cycle length (days)', default=28,
        validators=[MinValueValidator(15), MaxValueValidator(60)])
    avg_period_length = models.PositiveSmallIntegerField(
        'Average period length (days)', default=5,
        validators=[MinValueValidator(1), MaxValueValidator(14)])
    onboarding_completed = models.BooleanField(default=False)

    # Profile picture upload
    profile_picture = models.ImageField(
        upload_to='profile_pictures/',
        blank=True,
        null=True
    )

    # ---- Daily health goals (used by the dashboard progress bars) ----
    water_goal = models.FloatField(
        default=2.5, validators=[MinValueValidator(0.5), MaxValueValidator(10)],
        help_text='Litres per day')
    sleep_goal = models.FloatField(
        default=8, validators=[MinValueValidator(3), MaxValueValidator(14)],
        help_text='Hours per night')
    steps_goal = models.PositiveIntegerField(
        default=8000, validators=[MinValueValidator(500), MaxValueValidator(50000)],
        help_text='Steps per day')
    calorie_goal = models.PositiveIntegerField(
        default=2000, validators=[MinValueValidator(800), MaxValueValidator(6000)],
        help_text='Calories eaten per day (kcal)')
    active_minutes_goal = models.PositiveIntegerField(
        default=30, validators=[MinValueValidator(5), MaxValueValidator(300)],
        help_text='Exercise minutes per day')

    def __str__(self):
        return f'{self.full_name} ({self.user.username})'


class HealthRecord(models.Model):
    """One row per user per day: water, sleep, steps and mood."""

    class ApprovalStatus(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='health_records',
        null=True,
        blank=True,
    )

    date = models.DateField()
    water = models.FloatField(default=0, validators=[MinValueValidator(0), MaxValueValidator(10)])
    sleep = models.FloatField(default=0, validators=[MinValueValidator(0), MaxValueValidator(24)])
    steps = models.PositiveIntegerField(default=0, validators=[MaxValueValidator(100000)])
    mood = models.IntegerField(default=3, validators=[MinValueValidator(1), MaxValueValidator(5)])
    weight_kg = models.FloatField(
        'Weight (kg)', null=True, blank=True,
        validators=[MinValueValidator(20), MaxValueValidator(400)])

    # DEPRECATED: the approve/reject workflow was removed from the app.  The column is
    # kept (unused) so that no existing data is dropped by the upgrade.
    approval_status = models.CharField(
        max_length=10,
        choices=ApprovalStatus.choices,
        default=ApprovalStatus.PENDING,
    )
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        constraints = [
            # A user can only have ONE daily record per date (no duplicates).
            models.UniqueConstraint(
                fields=['user', 'date'], name='one_health_record_per_user_per_day',
                violation_error_message='You already have a daily log for this date. Edit it instead.',
            ),
        ]

    def __str__(self):
        owner = self.user.username if self.user else 'Unassigned'
        return f'{owner} - {self.date}'


class Workout(models.Model):
    """A single exercise session."""

    class ActivityType(models.TextChoices):
        WALKING = 'walking', 'Walking'
        RUNNING = 'running', 'Running'
        CYCLING = 'cycling', 'Cycling'
        GYM = 'gym', 'Gym / Strength'
        YOGA = 'yoga', 'Yoga'
        SWIMMING = 'swimming', 'Swimming'
        SPORTS = 'sports', 'Sports'
        OTHER = 'other', 'Other'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='workouts')
    date = models.DateField()
    activity_type = models.CharField(max_length=20, choices=ActivityType.choices)
    title = models.CharField(max_length=100, help_text='e.g. Morning jog')
    duration_minutes = models.PositiveIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(600)])
    calories_burned = models.PositiveIntegerField(
        validators=[MaxValueValidator(5000)])
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['-date', '-id']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'date', 'activity_type', 'title'],
                name='unique_workout_per_user_day',
                violation_error_message='You already logged this workout on that date.',
            ),
        ]

    def __str__(self):
        return f'{self.user.username}: {self.title} ({self.date})'


class FoodItem(models.Model):
    """Standardized food nutrition catalog with values normalized per 100 g."""

    class Category(models.TextChoices):
        GRAINS = 'grains', 'Rice, Breads & Grains'
        KERALA_SOUTH = 'kerala_south', 'Kerala & South Indian'
        INDIAN_DISHES = 'indian_dishes', 'Indian Curries & Meals'
        PROTEIN = 'protein', 'Meat, Fish, Eggs & Dal'
        VEGETABLES = 'vegetables', 'Vegetables'
        FRUITS = 'fruits', 'Fruits'
        DAIRY = 'dairy', 'Dairy & Alternatives'
        NUTS_SEEDS = 'nuts_seeds', 'Nuts & Seeds'
        SNACKS = 'snacks', 'Snacks & Sweets'
        BEVERAGES = 'beverages', 'Beverages'
        FAST_FOOD = 'fast_food', 'Fast Food & International'

    name = models.CharField(max_length=150, unique=True)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.GRAINS)
    aliases = models.TextField(
        blank=True,
        help_text='Comma-separated alternative spellings, local names, or search keywords.',
    )
    calories_per_100g = models.FloatField(validators=[MinValueValidator(0), MaxValueValidator(1000)])
    protein_per_100g = models.FloatField(validators=[MinValueValidator(0), MaxValueValidator(100)])
    carbs_per_100g = models.FloatField(validators=[MinValueValidator(0), MaxValueValidator(100)])
    fat_per_100g = models.FloatField(validators=[MinValueValidator(0), MaxValueValidator(100)])
    fiber_per_100g = models.FloatField(default=0, validators=[MinValueValidator(0), MaxValueValidator(100)])
    serving_label = models.CharField(max_length=60, blank=True, default='100 g')
    serving_grams = models.FloatField(default=100, validators=[MinValueValidator(1), MaxValueValidator(2000)])
    is_processed = models.BooleanField(default=False)
    nutrient_tags = models.CharField(max_length=200, blank=True)
    source = models.CharField(max_length=120, blank=True, default='USDA / IFCT reference')
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def nutrition_for_grams(self, grams):
        """Return calculated calories and macros for the given gram quantity."""
        factor = float(grams) / 100.0
        return {
            'calories': round(self.calories_per_100g * factor, 1),
            'protein_g': round(self.protein_per_100g * factor, 1),
            'carbs_g': round(self.carbs_per_100g * factor, 1),
            'fat_g': round(self.fat_per_100g * factor, 1),
            'fiber_g': round(self.fiber_per_100g * factor, 1),
        }

    def as_dict(self):
        return {
            'id': self.pk,
            'name': self.name,
            'category': self.category,
            'category_label': self.get_category_display(),
            'calories_per_100g': self.calories_per_100g,
            'protein_per_100g': self.protein_per_100g,
            'carbs_per_100g': self.carbs_per_100g,
            'fat_per_100g': self.fat_per_100g,
            'fiber_per_100g': self.fiber_per_100g,
            'serving_label': self.serving_label,
            'serving_grams': self.serving_grams,
            'is_processed': self.is_processed,
            'nutrient_tags': self.nutrient_tags,
            'source': self.source,
        }

    def __str__(self):
        return f'{self.name} ({self.calories_per_100g:.0f} kcal/100g)'


class Meal(models.Model):
    """A single meal or snack with its calories and macronutrients."""

    class MealType(models.TextChoices):
        BREAKFAST = 'breakfast', 'Breakfast'
        LUNCH = 'lunch', 'Lunch'
        DINNER = 'dinner', 'Dinner'
        SNACK = 'snack', 'Snack'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='meals')
    date = models.DateField()
    meal_type = models.CharField(max_length=20, choices=MealType.choices)
    name = models.CharField(max_length=200, help_text='e.g. Oats with banana')
    calories = models.PositiveIntegerField(validators=[MaxValueValidator(5000)])
    carbs_g = models.FloatField('Carbs (g)', default=0, validators=[MinValueValidator(0), MaxValueValidator(1000)])
    protein_g = models.FloatField('Protein (g)', default=0, validators=[MinValueValidator(0), MaxValueValidator(500)])
    fat_g = models.FloatField('Fat (g)', default=0, validators=[MinValueValidator(0), MaxValueValidator(500)])
    fiber_g = models.FloatField('Fiber (g)', default=0, validators=[MinValueValidator(0), MaxValueValidator(500)])
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['-date', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'date', 'meal_type', 'name'],
                name='unique_meal_per_user_day',
                violation_error_message='You already logged this meal on that date.',
            ),
        ]

    def __str__(self):
        return f'{self.user.username}: {self.name} ({self.date})'


class MealItem(models.Model):
    """An individual food item and gram quantity inside a logged Meal."""

    meal = models.ForeignKey(Meal, on_delete=models.CASCADE, related_name='items')
    food = models.ForeignKey(FoodItem, on_delete=models.SET_NULL, null=True, blank=True, related_name='meal_items')
    food_name = models.CharField(max_length=150)
    quantity_g = models.FloatField(validators=[MinValueValidator(1), MaxValueValidator(5000)])
    calories = models.FloatField(default=0, validators=[MinValueValidator(0)])
    carbs_g = models.FloatField(default=0, validators=[MinValueValidator(0)])
    protein_g = models.FloatField(default=0, validators=[MinValueValidator(0)])
    fat_g = models.FloatField(default=0, validators=[MinValueValidator(0)])
    fiber_g = models.FloatField(default=0, validators=[MinValueValidator(0)])

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.food_name} ({self.quantity_g:g} g)'


# ===========================================================================
#  Menstrual cycle tracking (optional, opt-in)
# ===========================================================================
class MenstrualCycle(models.Model):
    """One period: start date (+ optional end date).  Cycle length is DERIVED from the
    gap between consecutive start dates, so it is never stored twice."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='cycles')
    period_start = models.DateField()
    period_end = models.DateField(null=True, blank=True)
    notes = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['-period_start']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'period_start'], name='one_cycle_per_user_start_date',
                violation_error_message='You already logged a period starting on that date.'),
        ]

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.period_end and self.period_start and self.period_end < self.period_start:
            raise ValidationError({'period_end': 'The end date cannot be before the start date.'})
        if self.period_end and self.period_start and (self.period_end - self.period_start).days > 20:
            raise ValidationError({'period_end': 'A period longer than 21 days looks like a typing mistake.'})

    def __str__(self):
        return f'{self.user.username}: period from {self.period_start}'


class MenstrualSymptom(models.Model):
    class Symptom(models.TextChoices):
        CRAMPS = 'cramps', 'Cramps'
        HEADACHE = 'headache', 'Headache'
        FATIGUE = 'fatigue', 'Fatigue'
        BLOATING = 'bloating', 'Bloating'
        MOOD = 'mood_changes', 'Mood changes'
        BACK_PAIN = 'back_pain', 'Back pain'
        NAUSEA = 'nausea', 'Nausea'
        OTHER = 'other', 'Other'

    class Severity(models.IntegerChoices):
        MILD = 1, 'Mild'
        MODERATE = 2, 'Moderate'
        SEVERE = 3, 'Severe'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='cycle_symptoms')
    date = models.DateField()
    symptom = models.CharField(max_length=20, choices=Symptom.choices)
    severity = models.PositiveSmallIntegerField(choices=Severity.choices, default=Severity.MILD)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['-date', 'symptom']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'date', 'symptom'], name='one_symptom_per_user_day',
                violation_error_message='You already logged that symptom for that date.'),
        ]

    def __str__(self):
        return f'{self.user.username}: {self.symptom} ({self.date})'


# ===========================================================================
#  Administration: categories, announcements, audit log
# ===========================================================================
class TrackerCategory(models.Model):
    """A tracker category managed by administrators.

    User records are NOT linked to this table by a foreign key, so deleting a category can
    never delete anyone's health data.  System categories can only be switched off.
    """
    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=70, unique=True)
    description = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=True)
    is_system = models.BooleanField(default=False, help_text='Built-in category: cannot be deleted, only deactivated.')
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'tracker categories'

    def __str__(self):
        return self.name


class Announcement(models.Model):
    class Level(models.TextChoices):
        INFO = 'info', 'Information'
        SUCCESS = 'success', 'Good news'
        WARNING = 'warning', 'Important'

    title = models.CharField(max_length=120)
    message = models.TextField(max_length=1000)
    level = models.CharField(max_length=10, choices=Level.choices, default=Level.INFO)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='announcements')
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class AdminAuditLog(models.Model):
    """Who looked at / removed private data, and when (accountability for administrators)."""
    admin = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='audit_entries')
    action = models.CharField(max_length=40)
    detail = models.CharField(max_length=250, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f'{self.created_at:%Y-%m-%d %H:%M} {self.action}'
