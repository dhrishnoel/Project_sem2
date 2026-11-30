"""Seed six realistic demo users and related health tracking data.

Usage:
    python manage.py seed_demo

Safe to run repeatedly: existing users and records are never modified or deleted,
and duplicate records are skipped.
"""
from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from tracker.models import (
    AdminAuditLog,
    Announcement,
    FoodItem,
    HealthRecord,
    Meal,
    MealItem,
    MenstrualCycle,
    MenstrualSymptom,
    TrackerCategory,
    UserProfile,
    Workout,
)

DEMO_PASSWORD = 'Demo@12345'

SYSTEM_CATEGORIES = [
    ('Fitness', 'fitness', 'Workouts, exercise minutes and calories burned.'),
    ('Nutrition', 'nutrition', 'Meals, calories and macronutrients.'),
    ('Hydration', 'hydration', 'Daily water intake.'),
    ('Sleep', 'sleep', 'Sleep duration.'),
    ('Weight', 'weight', 'Body-weight tracking.'),
    (
        'Menstrual Tracking',
        'menstrual-tracking',
        'Optional cycle tracking (opt-in per user). Switching it off hides the feature for everyone.',
    ),
]

CUSTOM_CATEGORIES = [
    (
        'Mindfulness',
        'mindfulness',
        'Breathwork, meditation, and daily stress-management check-ins.',
    ),
    (
        'Recovery & Stretching',
        'recovery-stretching',
        'Mobility drills, post-workout stretching, and active rest days.',
    ),
]

ANNOUNCEMENTS = [
    {
        'title': 'Welcome to HealthTracker',
        'message': (
            'Log your daily water, sleep, steps, workouts, and meals to unlock '
            'weekly consistency scores and personalised nutrition insights.'
        ),
        'level': Announcement.Level.INFO,
        'is_active': True,
    },
    {
        'title': 'Indian & Kerala Food Catalog Updated',
        'message': (
            'Search 140+ standardized Indian, Kerala, and international foods in the '
            'Meals builder for automatic calorie, macro, and fiber calculation.'
        ),
        'level': Announcement.Level.SUCCESS,
        'is_active': True,
    },
    {
        'title': 'Check Your Weekly Progress Report',
        'message': (
            'Visit Reports to compare this week against last week across steps, '
            'hydration, sleep quality, and workout consistency.'
        ),
        'level': Announcement.Level.INFO,
        'is_active': True,
    },
]

DEMO_USERS = [
    {
        'username': 'demo_user1',
        'email': 'demo_user1@healthtracker.example',
        'first_name': 'Rohan',
        'last_name': 'Kulkarni',
        'profile': {
            'full_name': 'Rohan Kulkarni',
            'age': 28,
            'gender': UserProfile.Gender.MALE,
            'height_cm': 177,
            'weight_kg': 84.5,
            'fitness_goal': UserProfile.FitnessGoal.LOSE_WEIGHT,
            'activity_level': UserProfile.ActivityLevel.LIGHT,
            'water_goal': 3.0,
            'sleep_goal': 7.5,
            'steps_goal': 9000,
            'calorie_goal': 1950,
            'active_minutes_goal': 35,
            'track_menstrual_cycle': False,
        },
        # 7 recent days (day_offset 6..0 -> 6 days ago .. today)
        'health_days': [
            (6, 2.4, 6.5, 6850, 3, 85.1),
            (5, 2.8, 7.0, 8120, 4, 85.0),
            (4, 2.6, 7.5, 9240, 4, 84.8),
            (3, 3.1, 7.0, 7650, 3, 84.8),
            (2, 2.9, 8.0, 9640, 5, 84.6),
            (1, 3.0, 7.5, 8890, 4, 84.6),
            (0, 2.7, 7.5, 9150, 4, 84.5),
        ],
        'workouts': [
            (6, Workout.ActivityType.WALKING, 'Brisk Evening Walk', 35, 165),
            (4, Workout.ActivityType.CYCLING, 'Neighborhood Cycling Loop', 40, 290),
            (2, Workout.ActivityType.GYM, 'Full-Body Resistance Circuit', 45, 275),
            (0, Workout.ActivityType.WALKING, 'Morning Park Walk', 30, 145),
        ],
        'meals': [
            (5, Meal.MealType.BREAKFAST, 'Oats with Banana & Almonds',
             [('Cooked Oats (Oatmeal)', 200), ('Banana', 100), ('Almonds', 15)],
             (318, 50.0, 9.3, 10.8, 7.9)),
            (4, Meal.MealType.LUNCH, 'Matta Rice, Dal & Fish Curry',
             [('Kerala Matta Red Rice (Cooked)', 180), ('Dal Tadka (Cooked Toor Dal)', 120), ('Kerala Fish Curry (Meen Curry)', 150)],
             (514, 64.9, 30.6, 14.1, 8.7)),
            (3, Meal.MealType.SNACK, 'Roasted Makhana & Guava',
             [('Roasted Makhana (Fox Nuts)', 30), ('Guava', 120)],
             (188, 40.2, 6.0, 1.4, 10.8)),
            (2, Meal.MealType.DINNER, 'Chapati with Palak Paneer',
             [('Wheat Chapati / Roti', 100), ('Palak Paneer', 160)],
             (534, 65.7, 23.2, 20.6, 13.4)),
            (1, Meal.MealType.LUNCH, 'Grilled Chicken & Sweet Potato',
             [('Grilled / Boiled Chicken Breast', 160), ('Boiled Sweet Potato', 150), ('Steamed Broccoli', 100)],
             (434, 38.3, 55.0, 6.3, 8.3)),
            (0, Meal.MealType.BREAKFAST, 'Idli & Vegetable Sambar',
             [('Idli', 150), ('Sambar', 180)],
             (336, 61.4, 11.9, 4.4, 6.1)),
        ],
    },
    {
        'username': 'demo_user2',
        'email': 'demo_user2@healthtracker.example',
        'first_name': 'Ananya',
        'last_name': 'Menon',
        'profile': {
            'full_name': 'Ananya Menon',
            'age': 24,
            'gender': UserProfile.Gender.FEMALE,
            'height_cm': 163,
            'weight_kg': 58.0,
            'fitness_goal': UserProfile.FitnessGoal.IMPROVE_FITNESS,
            'activity_level': UserProfile.ActivityLevel.MODERATE,
            'water_goal': 2.5,
            'sleep_goal': 8.0,
            'steps_goal': 10000,
            'calorie_goal': 2000,
            'active_minutes_goal': 45,
            'track_menstrual_cycle': False,
        },
        'health_days': [
            (6, 2.2, 7.5, 9800, 4, 58.2),
            (5, 2.6, 8.0, 11200, 5, 58.1),
            (4, 2.4, 7.5, 10450, 4, 58.1),
            (3, 2.8, 8.5, 12100, 5, 58.0),
            (2, 2.3, 7.0, 8950, 3, 58.2),
            (1, 2.7, 8.0, 10820, 4, 58.0),
            (0, 2.5, 8.0, 10340, 5, 58.0),
        ],
        'workouts': [
            (6, Workout.ActivityType.RUNNING, '5K Morning Tempo Run', 32, 310),
            (5, Workout.ActivityType.YOGA, 'Sunrise Vinyasa Flow', 40, 145),
            (3, Workout.ActivityType.CYCLING, 'Interval Spin Ride', 45, 360),
            (1, Workout.ActivityType.GYM, 'Core & Lower Body Strength', 45, 260),
            (0, Workout.ActivityType.RUNNING, 'Recovery Jog', 28, 255),
        ],
        'meals': [
            (6, Meal.MealType.BREAKFAST, 'Puttu & Kadala Curry',
             [('Puttu (Steamed Rice Puttu)', 150), ('Kadala Curry (Black Chickpea Curry)', 140)],
             (472, 84.4, 14.1, 8.4, 9.3)),
            (5, Meal.MealType.LUNCH, 'Kerala Meals with Thoran & Fish',
             [('Kerala Matta Red Rice (Cooked)', 160), ('Thoran (Cabbage / Beans Stir-Fry)', 100), ('Kerala Fish Curry (Meen Curry)', 140)],
             (431, 49.1, 23.9, 15.0, 6.8)),
            (4, Meal.MealType.SNACK, 'Greek Yogurt & Pomegranate',
             [('Greek Yogurt (Plain)', 150), ('Pomegranate', 100), ('Chia Seeds', 10)],
             (277, 28.3, 16.9, 11.8, 7.4)),
            (3, Meal.MealType.DINNER, 'Appam with Vegetable Stew',
             [('Appam (Palappam)', 140), ('Vegetable Stew (Ishtu)', 180)],
             (368, 60.8, 7.5, 10.4, 5.5)),
            (2, Meal.MealType.LUNCH, 'Brown Rice & Chicken Curry',
             [('Cooked Brown Rice', 170), ('Indian Chicken Curry', 160), ('Cucumber (Raw)', 80)],
             (466, 50.0, 31.4, 16.0, 4.7)),
            (1, Meal.MealType.SNACK, 'Banana & Roasted Peanuts',
             [('Banana', 110), ('Roasted Peanuts', 25)],
             (245, 30.4, 7.3, 12.8, 5.0)),
            (0, Meal.MealType.BREAKFAST, 'Egg Omelette & Whole Wheat Toast',
             [('Egg Omelette', 120), ('Whole Wheat Bread', 70)],
             (382, 30.8, 22.5, 18.6, 5.1)),
        ],
    },
    {
        'username': 'demo_user3',
        'email': 'demo_user3@healthtracker.example',
        'first_name': 'Vikram',
        'last_name': 'Deshmukh',
        'profile': {
            'full_name': 'Vikram Deshmukh',
            'age': 34,
            'gender': UserProfile.Gender.MALE,
            'height_cm': 181,
            'weight_kg': 78.0,
            'fitness_goal': UserProfile.FitnessGoal.BUILD_MUSCLE,
            'activity_level': UserProfile.ActivityLevel.ACTIVE,
            'water_goal': 3.5,
            'sleep_goal': 8.0,
            'steps_goal': 8500,
            'calorie_goal': 2600,
            'active_minutes_goal': 60,
            'track_menstrual_cycle': False,
        },
        'health_days': [
            (6, 3.3, 7.5, 8600, 4, 77.6),
            (5, 3.6, 8.0, 9400, 5, 77.7),
            (4, 3.4, 8.0, 8250, 4, 77.8),
            (3, 3.8, 8.5, 10120, 5, 77.8),
            (2, 3.2, 7.5, 7900, 4, 77.9),
            (1, 3.5, 8.0, 9150, 5, 78.0),
            (0, 3.4, 8.0, 8840, 5, 78.0),
        ],
        'workouts': [
            (6, Workout.ActivityType.GYM, 'Push Day: Chest & Shoulders', 60, 360),
            (4, Workout.ActivityType.GYM, 'Pull Day: Back & Biceps', 65, 385),
            (3, Workout.ActivityType.RUNNING, 'Hill Sprint Conditioning', 30, 340),
            (1, Workout.ActivityType.GYM, 'Leg Day: Squats & Deadlifts', 60, 410),
            (0, Workout.ActivityType.SWIMMING, 'Freestyle Recovery Laps', 35, 290),
        ],
        'meals': [
            (5, Meal.MealType.BREAKFAST, 'Boiled Eggs, Oats & Milk',
             [('Boiled Egg', 150), ('Cooked Oats (Oatmeal)', 220), ('Whole Cow Milk', 200)],
             (511, 37.7, 30.8, 25.8, 3.7)),
            (4, Meal.MealType.LUNCH, 'Tandoori Chicken & Rice Bowl',
             [('Tandoori Chicken', 220), ('Cooked White Rice', 220), ('Cucumber (Raw)', 100)],
             (693, 70.5, 61.6, 17.5, 1.9)),
            (3, Meal.MealType.SNACK, 'Peanut Butter Toast & Banana',
             [('Whole Wheat Bread', 80), ('Peanut Butter', 30), ('Banana', 110)],
             (472, 64.0, 19.1, 18.2, 10.3)),
            (2, Meal.MealType.DINNER, 'Grilled Fish, Chapati & Dal',
             [('Grilled / Steamed Fish', 200), ('Wheat Chapati / Roti', 120), ('Dal Tadka (Cooked Toor Dal)', 150)],
             (817, 89.8, 66.5, 20.8, 16.7)),
            (1, Meal.MealType.LUNCH, 'Rajma Masala & Brown Rice',
             [('Rajma Masala (Kidney Bean Curry)', 220), ('Cooked Brown Rice', 200), ('Plain Curd / Yogurt', 120)],
             (596, 94.0, 23.7, 14.1, 15.5)),
            (0, Meal.MealType.BREAKFAST, 'Egg Bhurji & Whole Wheat Bread',
             [('Egg Bhurji (Scrambled Eggs)', 160), ('Whole Wheat Bread', 90)],
             (491, 42.3, 29.0, 22.6, 7.3)),
        ],
    },
    {
        'username': 'demo_user4',
        'email': 'demo_user4@healthtracker.example',
        'first_name': 'Jordan',
        'last_name': 'Patel',
        'profile': {
            'full_name': 'Jordan Patel',
            'age': 41,
            'gender': UserProfile.Gender.NON_BINARY,
            'height_cm': 170,
            'weight_kg': 71.5,
            'fitness_goal': UserProfile.FitnessGoal.GENERAL_HEALTH,
            'activity_level': UserProfile.ActivityLevel.SEDENTARY,
            'water_goal': 2.2,
            'sleep_goal': 7.5,
            'steps_goal': 6500,
            'calorie_goal': 1850,
            'active_minutes_goal': 25,
            'track_menstrual_cycle': False,
        },
        'health_days': [
            (6, 1.8, 6.0, 4650, 3, 71.6),
            (5, 2.0, 6.5, 5200, 3, 71.6),
            (4, 2.1, 7.0, 6100, 4, 71.5),
            (3, 1.9, 6.5, 4980, 3, 71.6),
            (2, 2.3, 7.5, 6740, 4, 71.5),
            (1, 2.2, 7.5, 6420, 4, 71.4),
            (0, 2.4, 8.0, 6950, 5, 71.5),
        ],
        'workouts': [
            (5, Workout.ActivityType.WALKING, 'Lunchtime Stroll', 25, 105),
            (3, Workout.ActivityType.YOGA, 'Evening Desk-Stretch Yoga', 30, 100),
            (2, Workout.ActivityType.WALKING, 'Steady Neighborhood Walk', 35, 145),
            (0, Workout.ActivityType.CYCLING, 'Relaxed Stationary Cycle', 25, 175),
        ],
        'meals': [
            (4, Meal.MealType.BREAKFAST, 'Vegetable Poha & Curd',
             [('Poha (Flattened Rice)', 160), ('Plain Curd / Yogurt', 100)],
             (314, 53.0, 8.5, 7.6, 2.2)),
            (3, Meal.MealType.LUNCH, 'Moong Dal Khichdi & Buttermilk',
             [('Moong Dal Khichdi', 250), ('Buttermilk (Sambharam / Chaas)', 200)],
             (332, 51.0, 13.7, 8.0, 5.3)),
            (2, Meal.MealType.SNACK, 'Apple & Walnuts',
             [('Apple', 150), ('Walnuts', 20)],
             (209, 23.4, 3.5, 13.3, 4.9)),
            (1, Meal.MealType.DINNER, 'Plain Dosa & Sambar',
             [('Plain Dosa', 140), ('Sambar', 180)],
             (352, 57.0, 10.5, 8.5, 6.3)),
            (0, Meal.MealType.LUNCH, 'Chapati, Dal Tadka & Thoran',
             [('Wheat Chapati / Roti', 90), ('Dal Tadka (Cooked Toor Dal)', 150), ('Thoran (Cabbage / Beans Stir-Fry)', 100)],
             (536, 80.4, 19.8, 15.0, 17.1)),
        ],
    },
    {
        'username': 'demo_user5',
        'email': 'demo_user5@healthtracker.example',
        'first_name': 'Priya',
        'last_name': 'Nair',
        'profile': {
            'full_name': 'Priya Nair',
            'age': 26,
            'gender': UserProfile.Gender.FEMALE,
            'height_cm': 160,
            'weight_kg': 56.5,
            'fitness_goal': UserProfile.FitnessGoal.MAINTAIN,
            'activity_level': UserProfile.ActivityLevel.MODERATE,
            'water_goal': 2.5,
            'sleep_goal': 8.0,
            'steps_goal': 8500,
            'calorie_goal': 1900,
            'active_minutes_goal': 40,
            'track_menstrual_cycle': True,
            'avg_cycle_length': 28,
            'avg_period_length': 5,
        },
        'health_days': [
            (6, 2.4, 8.0, 8450, 4, 56.5),
            (5, 2.5, 7.5, 7900, 3, 56.6),
            (4, 2.8, 7.0, 6500, 3, 56.8),
            (3, 2.7, 7.5, 7400, 3, 56.7),
            (2, 2.6, 8.0, 8820, 4, 56.6),
            (1, 2.5, 8.0, 9120, 4, 56.5),
            (0, 2.7, 8.5, 8960, 5, 56.5),
        ],
        'workouts': [
            (6, Workout.ActivityType.RUNNING, 'Easy Morning Jog', 30, 270),
            (4, Workout.ActivityType.YOGA, 'Gentle Restorative Yoga', 35, 110),
            (2, Workout.ActivityType.CYCLING, 'Park Bike Ride', 40, 285),
            (1, Workout.ActivityType.GYM, 'Upper Body Toning', 40, 220),
            (0, Workout.ActivityType.WALKING, 'Sunset Coastal Walk', 35, 155),
        ],
        'meals': [
            (5, Meal.MealType.BREAKFAST, 'Appam & Boiled Eggs',
             [('Appam (Palappam)', 130), ('Boiled Egg', 100)],
             (353, 41.1, 16.4, 12.9, 1.4)),
            (4, Meal.MealType.LUNCH, 'Kerala Matta Rice, Sambar & Thoran',
             [('Kerala Matta Red Rice (Cooked)', 160), ('Sambar', 160), ('Thoran (Cabbage / Beans Stir-Fry)', 100)],
             (374, 59.4, 10.9, 10.1, 9.8)),
            (3, Meal.MealType.SNACK, 'Tender Coconut Water & Almonds',
             [('Tender Coconut Water', 250), ('Almonds', 20)],
             (163, 13.6, 6.0, 10.5, 5.3)),
            (2, Meal.MealType.DINNER, 'Grilled Fish & Steamed Broccoli',
             [('Grilled / Steamed Fish', 160), ('Steamed Broccoli', 120), ('Wheat Chapati / Roti', 60)],
             (447, 42.1, 45.5, 11.4, 9.5)),
            (1, Meal.MealType.LUNCH, 'Egg Curry & Red Rice',
             [('Egg Curry (Mutta Curry)', 160), ('Kerala Matta Red Rice (Cooked)', 170)],
             (421, 47.4, 17.8, 17.5, 4.5)),
            (0, Meal.MealType.BREAKFAST, 'Oats, Skimmed Milk & Papaya',
             [('Cooked Oats (Oatmeal)', 180), ('Skimmed / Toned Milk', 150), ('Papaya', 120)],
             (232, 42.1, 10.2, 3.4, 5.1)),
        ],
        'cycles': [
            (60, 56, 'Regular 5-day cycle; mild cramps on day 1.'),
            (32, 28, 'Steady energy; light flow by day 4.'),
            (4, 0, 'On schedule; prioritized rest and hydration.'),
        ],
        'symptoms': [
            (32, MenstrualSymptom.Symptom.CRAMPS, MenstrualSymptom.Severity.MILD),
            (4, MenstrualSymptom.Symptom.CRAMPS, MenstrualSymptom.Severity.MODERATE),
            (4, MenstrualSymptom.Symptom.FATIGUE, MenstrualSymptom.Severity.MODERATE),
            (3, MenstrualSymptom.Symptom.BLOATING, MenstrualSymptom.Severity.MILD),
        ],
    },
    {
        'username': 'demo_user6',
        'email': 'demo_user6@healthtracker.example',
        'first_name': 'Neha',
        'last_name': 'Varma',
        'profile': {
            'full_name': 'Neha Varma',
            'age': 31,
            'gender': UserProfile.Gender.FEMALE,
            'height_cm': 166,
            'weight_kg': 63.0,
            'fitness_goal': UserProfile.FitnessGoal.LOSE_WEIGHT,
            'activity_level': UserProfile.ActivityLevel.LIGHT,
            'water_goal': 2.8,
            'sleep_goal': 7.5,
            'steps_goal': 8000,
            'calorie_goal': 1750,
            'active_minutes_goal': 30,
            'track_menstrual_cycle': True,
            'avg_cycle_length': 30,
            'avg_period_length': 4,
        },
        'health_days': [
            (6, 2.3, 7.0, 7250, 3, 63.5),
            (5, 2.6, 7.5, 8140, 4, 63.4),
            (4, 2.5, 7.0, 7600, 4, 63.3),
            (3, 2.9, 8.0, 8620, 4, 63.2),
            (2, 2.7, 7.5, 8350, 5, 63.1),
            (1, 2.8, 7.5, 7920, 4, 63.1),
            (0, 2.9, 8.0, 8450, 5, 63.0),
        ],
        'workouts': [
            (6, Workout.ActivityType.WALKING, 'Morning Neighborhood Walk', 35, 150),
            (4, Workout.ActivityType.YOGA, 'Core & Flexibility Yoga', 35, 125),
            (2, Workout.ActivityType.CYCLING, 'Lakefront Cycle Session', 35, 250),
            (0, Workout.ActivityType.GYM, 'Light Dumbbell Strength', 35, 195),
        ],
        'meals': [
            (5, Meal.MealType.BREAKFAST, 'Idli, Sambar & Boiled Egg',
             [('Idli', 120), ('Sambar', 150), ('Boiled Egg', 50)],
             (350, 50.2, 16.0, 9.0, 5.0)),
            (4, Meal.MealType.LUNCH, 'Brown Rice & Chole Masala',
             [('Cooked Brown Rice', 150), ('Chole / Chana Masala', 160), ('Cucumber (Raw)', 80)],
             (423, 71.0, 15.4, 9.2, 12.1)),
            (3, Meal.MealType.SNACK, 'Boiled Chickpeas & Guava',
             [('Boiled Chickpeas (Chana)', 100), ('Guava', 120)],
             (246, 44.6, 12.0, 3.8, 14.1)),
            (2, Meal.MealType.DINNER, 'Chapati & Mixed Vegetable Kurma',
             [('Wheat Chapati / Roti', 80), ('Mixed Vegetable Kurma', 160)],
             (426, 62.8, 12.3, 14.3, 11.9)),
            (1, Meal.MealType.LUNCH, 'Grilled Chicken Salad Plate',
             [('Grilled / Boiled Chicken Breast', 150), ('Cucumber (Raw)', 100), ('Plain Curd / Yogurt', 100)],
             (324, 8.3, 50.7, 8.8, 0.5)),
            (0, Meal.MealType.BREAKFAST, 'Poha with Peanuts & Apple',
             [('Poha (Flattened Rice)', 150), ('Roasted Peanuts', 15), ('Apple', 120)],
             (387, 65.1, 8.7, 11.7, 6.3)),
        ],
        'cycles': [
            (70, 67, '4-day cycle with mild fatigue on day 1.'),
            (40, 37, 'Slightly heavier flow on day 2.'),
            (10, 7, 'Regular 30-day cycle interval.'),
        ],
        'symptoms': [
            (10, MenstrualSymptom.Symptom.CRAMPS, MenstrualSymptom.Severity.MODERATE),
            (10, MenstrualSymptom.Symptom.BACK_PAIN, MenstrualSymptom.Severity.MILD),
            (9, MenstrualSymptom.Symptom.HEADACHE, MenstrualSymptom.Severity.MODERATE),
            (8, MenstrualSymptom.Symptom.MOOD, MenstrualSymptom.Severity.MILD),
        ],
    },
]

AUDIT_ENTRIES = [
    (
        'create_category',
        'Verified built-in categories and added Mindfulness and Recovery & Stretching',
    ),
    (
        'create_announcement',
        'Published dashboard announcements for users',
    ),
    (
        'seed_demo_data',
        'Seeded demo_user1 through demo_user6 with 7 days of sample records',
    ),
]


class Command(BaseCommand):
    help = 'Create 6 demo user accounts (demo_user1..demo_user6) and realistic sample health data.'

    def _bump(self, counts, model_name, created):
        counts[model_name]['created' if created else 'skipped'] += 1

    def _compute_meal_items(self, items_spec, fallback_totals, foods_by_name):
        """Return (meal_totals_dict, item_dicts) using FoodItem catalog or fallback."""
        item_rows = []
        total_cal = total_carbs = total_protein = total_fat = total_fiber = 0.0

        for food_name, grams in items_spec:
            food = foods_by_name.get(food_name)
            if food is None:
                # Fallback if catalog was not seeded in a minimal test environment
                cal, carbs, protein, fat, fiber = fallback_totals
                return {
                    'calories': cal,
                    'carbs_g': carbs,
                    'protein_g': protein,
                    'fat_g': fat,
                    'fiber_g': fiber,
                }, []
            nut = food.nutrition_for_grams(grams)
            item_rows.append({
                'food': food,
                'food_name': food.name,
                'quantity_g': float(grams),
                **nut,
            })
            total_cal += nut['calories']
            total_carbs += nut['carbs_g']
            total_protein += nut['protein_g']
            total_fat += nut['fat_g']
            total_fiber += nut['fiber_g']

        return {
            'calories': round(total_cal),
            'carbs_g': round(total_carbs, 1),
            'protein_g': round(total_protein, 1),
            'fat_g': round(total_fat, 1),
            'fiber_g': round(total_fiber, 1),
        }, item_rows

    def handle(self, *args, **options):
        today = timezone.localdate()
        models_tracked = [
            'User',
            'UserProfile',
            'HealthRecord',
            'Workout',
            'Meal',
            'MealItem',
            'MenstrualCycle',
            'MenstrualSymptom',
            'TrackerCategory',
            'Announcement',
            'AdminAuditLog',
        ]
        counts = {name: {'created': 0, 'skipped': 0} for name in models_tracked}

        foods_by_name = {f.name: f for f in FoodItem.objects.all()}

        with transaction.atomic():
            user_group, _ = Group.objects.get_or_create(name='User')
            admin_user = (
                User.objects.filter(Q(is_superuser=True) | Q(groups__name='Admin'))
                .order_by('id')
                .first()
            )

            # 1. Seed / verify tracker categories without duplicating existing ones
            for name, slug, desc in SYSTEM_CATEGORIES:
                _, created = TrackerCategory.objects.get_or_create(
                    slug=slug,
                    defaults={
                        'name': name,
                        'description': desc,
                        'is_active': True,
                        'is_system': True,
                    },
                )
                self._bump(counts, 'TrackerCategory', created)

            for name, slug, desc in CUSTOM_CATEGORIES:
                _, created = TrackerCategory.objects.get_or_create(
                    slug=slug,
                    defaults={
                        'name': name,
                        'description': desc,
                        'is_active': True,
                        'is_system': False,
                    },
                )
                self._bump(counts, 'TrackerCategory', created)

            # 2. Seed the 6 demo users and all related records
            for spec in DEMO_USERS:
                user, user_created = User.objects.get_or_create(
                    username=spec['username'],
                    defaults={
                        'email': spec['email'],
                        'first_name': spec['first_name'],
                        'last_name': spec['last_name'],
                        'is_active': True,
                    },
                )
                if user_created:
                    user.set_password(DEMO_PASSWORD)
                    user.save(update_fields=['password'])
                user.groups.add(user_group)
                self._bump(counts, 'User', user_created)

                profile_defaults = dict(spec['profile'], onboarding_completed=True)
                _, profile_created = UserProfile.objects.get_or_create(
                    user=user,
                    defaults=profile_defaults,
                )
                self._bump(counts, 'UserProfile', profile_created)

                anchor_date = (
                    HealthRecord.objects.filter(user=user)
                    .order_by('-date')
                    .values_list('date', flat=True)
                    .first()
                    or today
                )

                for offset, water, sleep, steps, mood, weight_kg in spec['health_days']:
                    day = anchor_date - timedelta(days=offset)
                    _, rec_created = HealthRecord.objects.get_or_create(
                        user=user,
                        date=day,
                        defaults={
                            'water': water,
                            'sleep': sleep,
                            'steps': steps,
                            'mood': mood,
                            'weight_kg': weight_kg,
                        },
                    )
                    self._bump(counts, 'HealthRecord', rec_created)

                for offset, activity_type, title, duration_minutes, calories_burned in spec['workouts']:
                    day = anchor_date - timedelta(days=offset)
                    _, workout_created = Workout.objects.get_or_create(
                        user=user,
                        date=day,
                        activity_type=activity_type,
                        title=title,
                        defaults={
                            'duration_minutes': duration_minutes,
                            'calories_burned': calories_burned,
                        },
                    )
                    self._bump(counts, 'Workout', workout_created)

                for offset, meal_type, meal_name, items_spec, fallback_totals in spec['meals']:
                    day = anchor_date - timedelta(days=offset)
                    totals, item_rows = self._compute_meal_items(
                        items_spec, fallback_totals, foods_by_name
                    )
                    meal_obj, meal_created = Meal.objects.get_or_create(
                        user=user,
                        date=day,
                        meal_type=meal_type,
                        name=meal_name,
                        defaults=totals,
                    )
                    self._bump(counts, 'Meal', meal_created)
                    if meal_created and item_rows:
                        MealItem.objects.bulk_create([
                            MealItem(meal=meal_obj, **row) for row in item_rows
                        ])
                        counts['MealItem']['created'] += len(item_rows)
                    elif not meal_created and item_rows:
                        counts['MealItem']['skipped'] += len(item_rows)

                for start_offset, end_offset, notes in spec.get('cycles', []):
                    period_start = anchor_date - timedelta(days=start_offset)
                    period_end = anchor_date - timedelta(days=end_offset)
                    _, cycle_created = MenstrualCycle.objects.get_or_create(
                        user=user,
                        period_start=period_start,
                        defaults={
                            'period_end': period_end,
                            'notes': notes,
                        },
                    )
                    self._bump(counts, 'MenstrualCycle', cycle_created)

                for sym_offset, symptom, severity in spec.get('symptoms', []):
                    sym_date = anchor_date - timedelta(days=sym_offset)
                    _, sym_created = MenstrualSymptom.objects.get_or_create(
                        user=user,
                        date=sym_date,
                        symptom=symptom,
                        defaults={'severity': severity},
                    )
                    self._bump(counts, 'MenstrualSymptom', sym_created)

            # 3. Supporting announcements & admin audit log entries
            for ann in ANNOUNCEMENTS:
                _, ann_created = Announcement.objects.get_or_create(
                    title=ann['title'],
                    defaults={
                        'message': ann['message'],
                        'level': ann['level'],
                        'is_active': ann['is_active'],
                        'created_by': admin_user,
                    },
                )
                self._bump(counts, 'Announcement', ann_created)

            for action, detail in AUDIT_ENTRIES:
                _, log_created = AdminAuditLog.objects.get_or_create(
                    action=action,
                    detail=detail,
                    defaults={'admin': admin_user},
                )
                self._bump(counts, 'AdminAuditLog', log_created)

        self.stdout.write(self.style.SUCCESS('Demo seeding complete:'))
        for model_name in models_tracked:
            c = counts[model_name]
            self.stdout.write(
                f"  {model_name:<18} created: {c['created']:>3} | skipped: {c['skipped']:>3}"
            )
        self.stdout.write('')
        self.stdout.write(
            f'Demo user accounts: demo_user1 .. demo_user6 (password: {DEMO_PASSWORD})'
        )
