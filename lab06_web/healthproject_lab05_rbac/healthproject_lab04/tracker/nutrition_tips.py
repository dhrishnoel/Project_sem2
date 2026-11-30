"""Nutrition guide content and personalized eating-habit recommendations.

Recommendations are strictly educational and based on general balanced-diet
principles and the user's own logged meals. No extreme diets, medical claims,
or shaming language are ever generated.
"""
from datetime import timedelta

from django.db.models import Sum
from django.utils import timezone

from .models import HealthRecord, Meal, MealItem

NUTRITION_DISCLAIMER = (
    'These food and nutrition suggestions are general educational guidance based on '
    'balanced eating principles and the meals you have logged. They are not medical '
    'or therapeutic diet advice. Consult a qualified doctor or registered dietitian '
    'for personal medical conditions or specific dietary needs.'
)

NUTRIENT_SPOTLIGHTS = [
    {
        'key': 'protein',
        'title': 'Protein-rich foods',
        'badge': 'Muscle & satiety',
        'color': 'var(--steps)',
        'summary': 'Supports muscle repair, steady energy, and keeps you fuller between meals.',
        'foods': [
            'Eggs (boiled, omelette, bhurji)',
            'Fish (sardines/mathi, mackerel/ayila, salmon, Kerala fish curry)',
            'Chicken breast, grilled chicken, or light chicken curry',
            'Dal (toor, moong), kadala (black chickpeas), rajma, and chole',
            'Paneer, firm tofu, soy chunks, curd, and Greek yogurt',
            'Roasted peanuts, almonds, and pumpkin seeds',
        ],
    },
    {
        'key': 'fiber',
        'title': 'Fiber-rich foods',
        'badge': 'Digestion & fullness',
        'color': 'var(--brand)',
        'summary': 'Aids healthy digestion, moderates blood-sugar spikes, and supports heart health.',
        'foods': [
            'Kerala matta red rice, brown rice, oats, and ragi',
            'Whole wheat chapati and wheat puttu',
            'Vegetables & thoran (cabbage, beans, spinach/cheera, broccoli, okra)',
            'Legumes: kadala curry, chickpeas, kidney beans, and moong dal',
            'Whole fruits: guava, apple with skin, papaya, banana, and orange',
            'Chia seeds, flax seeds, and almonds',
        ],
    },
    {
        'key': 'iron',
        'title': 'Iron-rich foods',
        'badge': 'Energy & oxygen transport',
        'color': 'var(--cal-out)',
        'summary': 'Helps carry oxygen in the blood and supports everyday energy levels.',
        'foods': [
            'Spinach / cheera (amaranth leaves) and palak paneer',
            'Ragi (finger millet), poha (flattened rice), and beetroot',
            'Black chickpeas (kadala), rajma, moong dal, and soy chunks',
            'Dates, raisins, and pomegranate',
            'Lean meat, fish, and pumpkin seeds',
        ],
        'tip': 'Pairing plant-based iron (dal, spinach, ragi) with vitamin C (lime juice, guava, tomato, orange) improves absorption.',
    },
    {
        'key': 'calcium',
        'title': 'Calcium-rich foods',
        'badge': 'Bones & teeth',
        'color': 'var(--water)',
        'summary': 'Essential for bone strength, muscle contraction, and nerve signalling.',
        'foods': [
            'Milk (whole or toned), plain curd (thayir/dahi), and buttermilk (sambharam)',
            'Paneer and calcium-set firm tofu',
            'Ragi (finger millet porridge / puttu)',
            'Leafy greens like spinach/cheera and drumstick (moringa)',
            'Almonds and chia seeds',
        ],
    },
]

MEAL_IDEAS = {
    'balanced_plate': {
        'title': 'How to build a balanced plate',
        'points': [
            'Fill about half your plate with non-starchy vegetables (thoran, avial, salad, steamed veggies, or sambar vegetables).',
            'Fill about a quarter with a quality protein source (fish, eggs, chicken, dal, kadala, paneer, or curd).',
            'Fill the remaining quarter with whole or minimally refined grains (matta rice, chapati, puttu, oats, or brown rice).',
            'Include small amounts of healthy fats (nuts, seeds, moderate coconut or cooking oil) and plenty of water.',
        ],
    },
    'breakfast': {
        'title': 'Healthy breakfast ideas',
        'ideas': [
            'Steamed rice puttu or wheat puttu with kadala curry (great carb + protein + fiber combo).',
            '2–3 idlis with vegetable sambar and a boiled egg or a small bowl of curd.',
            'Cooked oats made with milk, topped with sliced banana and 8–10 almonds or chia seeds.',
            '2 appams with vegetable stew or egg curry for a light, balanced morning meal.',
            'Vegetable poha or semolina upma paired with plain curd or roasted peanuts.',
        ],
    },
    'lunch_dinner': {
        'title': 'Healthy lunch & dinner suggestions',
        'ideas': [
            'Measured portion of Kerala matta rice (150 g) + sambar + fish curry + cabbage/beans thoran + buttermilk.',
            '2 whole wheat chapatis + palak paneer or chicken curry + cucumber-tomato salad.',
            'Moong dal khichdi with mixed vegetables and a bowl of plain curd.',
            'Grilled fish or chicken with steamed sweet potato and sautéed green beans or broccoli.',
            'Keep dinners slightly lighter and finish 2–3 hours before sleep when possible.',
        ],
    },
    'snacks': {
        'title': 'Smart snack alternatives',
        'swaps': [
            ('Instead of salted potato chips or banana chips', 'Try roasted makhana (fox nuts), boiled peanuts, or cucumber slices with curd.'),
            ('Instead of carbonated soda or packaged fruit drinks', 'Choose tender coconut water, fresh lime water (light sugar), or spiced buttermilk (sambharam).'),
            ('Instead of deep-fried fritters or sugary pastries', 'Have a fresh fruit (guava, apple, steamed nendran banana) with a small handful of almonds or walnuts.'),
            ('Instead of instant noodles in the evening', 'Try boiled chickpeas (chana) tossed with onion, tomato, and lemon, or a quick 2-egg omelette.'),
        ],
    },
    'hydration': {
        'title': 'Hydration & everyday nutrition habits',
        'points': [
            'Sip water steadily across the day (about 2–3 L depending on climate and activity) rather than all at once.',
            'Include hydrating traditional drinks like tender coconut water and unsweetened buttermilk (moru/sambharam).',
            'Prefer whole fruits over fruit juices so you get natural fiber along with vitamins.',
            'Eat at regular times and avoid skipping meals, which often leads to overly large portions or ultra-processed snacks later.',
        ],
    },
}


# Keywords used as a fallback only for legacy Meal entries created before FoodItem linking
_PROCESSED_KEYWORDS = (
    'pizza', 'burger', 'fries', 'chips', 'soda', 'coke', 'pepsi', 'cola',
    'noodles', 'maggi', 'parotta', 'porotta', 'samosa', 'fried chicken',
    'gulab jamun', 'chocolate', 'biscuit', 'pastry', 'cake', 'pazham pori',
    'vada', 'murukku', 'mixture', 'shawarma',
)


def _meal_is_processed(meal):
    items = list(meal.items.select_related('food'))
    if items:
        return any(it.food and it.food.is_processed for it in items)
    lower = (meal.name or '').lower()
    return any(kw in lower for kw in _PROCESSED_KEYWORDS)


def analyze_user_nutrition(user, profile, days=7):
    """Analyze the user's recent meals and return personalized suggestions.

    Requires at least 3 meals across at least 2 days before drawing trend
    conclusions, avoiding misleading advice from sparse data.
    """
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    meals = list(
        Meal.objects.filter(user=user, date__gte=start, date__lte=today)
        .prefetch_related('items__food')
        .order_by('-date', '-id')
    )

    meal_days = {m.date for m in meals}
    total_meals = len(meals)

    records = list(HealthRecord.objects.filter(user=user, date__gte=start, date__lte=today))
    water_days = [r.water for r in records if r.water and r.water > 0]
    avg_water = round(sum(water_days) / len(water_days), 2) if water_days else None

    if total_meals < 3 or len(meal_days) < 2:
        return {
            'has_enough_data': False,
            'days': days,
            'total_meals': total_meals,
            'meal_days': len(meal_days),
            'summary': None,
            'recommendations': [],
            'avg_water': avg_water,
        }

    n_days = len(meal_days)
    total_kcal = sum(m.calories for m in meals)
    total_protein = sum(m.protein_g for m in meals)
    total_carbs = sum(m.carbs_g for m in meals)
    total_fat = sum(m.fat_g for m in meals)
    total_fiber = sum(m.fiber_g for m in meals)

    avg_kcal = round(total_kcal / n_days)
    avg_protein = round(total_protein / n_days, 1)
    avg_carbs = round(total_carbs / n_days, 1)
    avg_fat = round(total_fat / n_days, 1)
    avg_fiber = round(total_fiber / n_days, 1)

    processed_meals = sum(1 for m in meals if _meal_is_processed(m))
    processed_pct = round(processed_meals / total_meals * 100)

    recommendations = []

    # 1. Protein check (general adult benchmark ~50 g/day or <14% of calories)
    protein_pct_kcal = (avg_protein * 4 / avg_kcal * 100) if avg_kcal > 0 else 0
    if avg_protein < 50 or protein_pct_kcal < 14:
        recommendations.append({
            'level': 'warn',
            'tag': 'Protein',
            'title': 'Boost your daily protein intake',
            'text': (
                'Adding a protein source to each main meal helps recovery, muscle maintenance, '
                'and keeps hunger steady through the day.'
            ),
            'evidence': f'Averaging {avg_protein} g protein/day across {n_days} logged days (general target ~50+ g/day).',
            'suggestions': ['Boiled eggs or omelette', 'Kerala fish curry or grilled chicken', 'Dal, kadala curry, paneer, tofu, or curd'],
        })
    else:
        recommendations.append({
            'level': 'good',
            'tag': 'Protein',
            'title': 'Protein intake looks solid',
            'text': 'Your recent meals include a steady amount of protein to support recovery and satiety.',
            'evidence': f'Averaging {avg_protein} g protein/day across {n_days} logged days.',
            'suggestions': [],
        })

    # 2. Fiber check (general benchmark ~22-25 g/day; flag below 18 g/day)
    if avg_fiber < 18:
        recommendations.append({
            'level': 'warn',
            'tag': 'Fiber',
            'title': 'Include more fiber-rich whole foods',
            'text': (
                'Your logged fiber is on the lower side. Swapping a refined grain for matta rice, '
                'oats, or chapati and adding vegetables or whole fruit makes a big difference.'
            ),
            'evidence': f'Averaging {avg_fiber} g fiber/day across {n_days} logged days (aim for 22–30 g/day).',
            'suggestions': ['Kerala matta red rice or oats', 'Cabbage/beans thoran, sambar, or spinach', 'Guava, papaya, apple, or kadala curry'],
        })
    else:
        recommendations.append({
            'level': 'good',
            'tag': 'Fiber',
            'title': 'Good fiber intake',
            'text': 'You are consistently including vegetables, whole grains, legumes, or fruits in your meals.',
            'evidence': f'Averaging {avg_fiber} g fiber/day across {n_days} logged days.',
            'suggestions': [],
        })

    # 3. Frequent processed / fried / sugary foods (supportive, zero shame)
    if processed_meals >= 3 or processed_pct >= 30:
        recommendations.append({
            'level': 'info',
            'tag': 'Balanced swaps',
            'title': 'Gentle swaps for convenience & fried foods',
            'text': (
                'Enjoying treats occasionally is completely fine! On busy days when fast food, '
                'fried snacks, or sugary drinks show up often, simple swaps can add more nutrients without feeling restrictive.'
            ),
            'evidence': f'{processed_meals} of your {total_meals} logged meals ({processed_pct}%) included fast food, fried snacks, or sweetened drinks.',
            'suggestions': ['Swap chips for roasted makhana or boiled peanuts', 'Swap soda for tender coconut water or buttermilk', 'Swap parotta/fried items occasionally for chapati or appam'],
        })

    # 4. Calorie balance vs user's own goal (safe & non-extreme)
    cal_goal = profile.calorie_goal
    if cal_goal:
        if avg_kcal < cal_goal * 0.72:
            recommendations.append({
                'level': 'info',
                'tag': 'Energy',
                'title': 'Logged calories are well below your daily target',
                'text': (
                    'If you have been eating normal meals, check that snacks, beverages, and cooking sides '
                    'are also logged so your nutrition totals stay accurate.'
                ),
                'evidence': f'Averaging {avg_kcal} kcal/day vs your {cal_goal} kcal goal.',
                'suggestions': ['Log evening snacks and drinks', 'Add nourishing staples like nuts, milk, eggs, or dal if under-eating'],
            })
        elif avg_kcal > cal_goal * 1.18:
            recommendations.append({
                'level': 'info',
                'tag': 'Portion balance',
                'title': 'Logged intake is slightly above your calorie target',
                'text': (
                    'Pairing meals with high-volume vegetables (thoran, salads, sambar) and lean proteins '
                    'helps keep meals satisfying while staying closer to your target.'
                ),
                'evidence': f'Averaging {avg_kcal} kcal/day vs your {cal_goal} kcal goal.',
                'suggestions': ['Add an extra serving of vegetables or salad', 'Watch portions of energy-dense fried items and oils'],
            })

    # 5. Hydration synergy
    if avg_water is not None and profile.water_goal and avg_water < profile.water_goal * 0.8:
        recommendations.append({
            'level': 'warn',
            'tag': 'Hydration',
            'title': 'Pair your meals with better hydration',
            'text': 'Drinking water or unsweetened buttermilk alongside meals supports digestion and helps reach your daily water goal.',
            'evidence': f'Averaging {avg_water} L/day vs your {profile.water_goal} L water goal.',
            'suggestions': ['Keep a water bottle nearby', 'Try tender coconut water or buttermilk (sambharam)'],
        })

    return {
        'has_enough_data': True,
        'days': days,
        'total_meals': total_meals,
        'meal_days': n_days,
        'summary': {
            'avg_calories': avg_kcal,
            'calorie_goal': cal_goal,
            'avg_protein': avg_protein,
            'avg_carbs': avg_carbs,
            'avg_fat': avg_fat,
            'avg_fiber': avg_fiber,
            'processed_meals': processed_meals,
            'processed_pct': processed_pct,
        },
        'recommendations': recommendations,
        'avg_water': avg_water,
    }
