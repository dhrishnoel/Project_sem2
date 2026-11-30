"""Smart food search (with alternative-spelling normalization) and server-side
meal nutrition calculation helpers.
"""
from difflib import SequenceMatcher
import json
import re

from django.core.exceptions import ValidationError

from .models import FoodItem

_SPELLING_MAP = {
    'chapathi': 'chapati',
    'chappathi': 'chapati',
    'chappati': 'chapati',
    'biriyani': 'biryani',
    'briyani': 'biryani',
    'porotta': 'parotta',
    'barotta': 'parotta',
    'parata': 'paratha',
    'idly': 'idli',
    'dosai': 'dosa',
    'thosai': 'dosa',
    'sambhar': 'sambar',
    'yoghurt': 'yogurt',
    'omlet': 'omelette',
    'omelet': 'omelette',
    'pittu': 'puttu',
    'aviyal': 'avial',
    'kichadi': 'khichdi',
    'khichadi': 'khichdi',
    'kadhala': 'kadala',
    'channa': 'chana',
    'palak': 'palak',
    'cheera': 'cheera',
    'thoran': 'thoran',
    'choru': 'choru',
    'mutta': 'mutta',
    'kozhi': 'kozhi',
    'meen': 'meen',
    'paal': 'paal',
    'chaya': 'chaya',
}


def normalize_text(text):
    """Normalize text for forgiving matching across Indian/English spelling variants."""
    s = re.sub(r'[^a-z0-9\s]+', ' ', (text or '').lower()).strip()
    tokens = []
    for tok in s.split():
        tok = _SPELLING_MAP.get(tok, tok)
        # Collapse common transliteration differences (th->t, dh->d, bh->b, ph->f, aa->a, ee->i, oo->u)
        tok = (
            tok.replace('th', 't')
               .replace('dh', 'd')
               .replace('bh', 'b')
               .replace('kh', 'k')
               .replace('gh', 'g')
               .replace('ph', 'f')
               .replace('aa', 'a')
               .replace('ee', 'i')
               .replace('oo', 'u')
        )
        tok = re.sub(r'(.)\1+', r'\1', tok)
        tokens.append(tok)
    return ' '.join(tokens)


def search_foods(query='', category='', limit=20):
    """Return matching FoodItem objects ordered by relevance."""
    qs = FoodItem.objects.all()
    if category and category in FoodItem.Category.values:
        qs = qs.filter(category=category)

    q = (query or '').strip().lower()
    if not q:
        return list(qs.order_by('name')[:limit])

    q_tokens = [t for t in re.split(r'\s+', q) if t]
    q_norm = normalize_text(q)
    q_norm_tokens = [t for t in q_norm.split() if t]

    scored = []
    for food in qs:
        name_l = food.name.lower()
        aliases_l = (food.aliases or '').lower()
        combined_l = f'{name_l} {aliases_l}'
        name_norm = normalize_text(food.name)
        combined_norm = normalize_text(combined_l)

        score = 0
        if name_l == q:
            score = 100
        elif name_l.startswith(q):
            score = 90
        elif any(w.startswith(q) for w in re.split(r'[\s,/()-]+', name_l) if w):
            score = 80
        elif all(tok in name_l for tok in q_tokens):
            score = 72
        elif all(tok in combined_l for tok in q_tokens):
            score = 64
        elif q_norm and q_norm in name_norm:
            score = 56
        elif q_norm_tokens and all(tok in combined_norm for tok in q_norm_tokens):
            score = 48
        else:
            # Fuzzy fallback for minor spelling typos
            best_ratio = SequenceMatcher(None, q_norm or q, name_norm).ratio()
            for alias in aliases_l.split(','):
                alias_norm = normalize_text(alias)
                if alias_norm:
                    best_ratio = max(best_ratio, SequenceMatcher(None, q_norm or q, alias_norm).ratio())
            if best_ratio >= 0.66:
                score = round(best_ratio * 40)

        if score > 0:
            scored.append((score, food.name, food))

    scored.sort(key=lambda row: (-row[0], row[1]))
    return [row[2] for row in scored[:limit]]


def parse_and_compute_meal_items(raw_json):
    """Parse JSON list of {food_id, quantity_g} and compute nutrition server-side."""
    try:
        payload = json.loads(raw_json or '[]')
    except (TypeError, ValueError):
        raise ValidationError('Invalid food selection payload. Please re-add your food items.')

    if not isinstance(payload, list) or not payload:
        raise ValidationError('Please search and add at least one food item to this meal.')
    if len(payload) > 30:
        raise ValidationError('A single meal can include at most 30 food items.')

    parsed = []
    food_ids = set()
    for entry in payload:
        if not isinstance(entry, dict):
            raise ValidationError('Invalid food item entry.')
        try:
            fid = int(entry.get('food_id'))
            qty = float(entry.get('quantity_g'))
        except (TypeError, ValueError):
            raise ValidationError('Each food item must have a valid food selection and quantity in grams.')
        if qty < 1 or qty > 5000:
            raise ValidationError('Quantity for each food item must be between 1 g and 5000 g.')
        food_ids.add(fid)
        parsed.append((fid, round(qty, 1)))

    foods_by_id = FoodItem.objects.in_bulk(food_ids)
    if len(foods_by_id) != len(food_ids):
        raise ValidationError('One or more selected foods could not be found in the food database.')

    computed_items = []
    total_cal = total_carbs = total_protein = total_fat = total_fiber = 0.0
    summary_parts = []

    for fid, qty in parsed:
        food = foods_by_id[fid]
        nut = food.nutrition_for_grams(qty)
        computed_items.append({
            'food': food,
            'food_name': food.name,
            'quantity_g': qty,
            'calories': nut['calories'],
            'carbs_g': nut['carbs_g'],
            'protein_g': nut['protein_g'],
            'fat_g': nut['fat_g'],
            'fiber_g': nut['fiber_g'],
        })
        total_cal += nut['calories']
        total_carbs += nut['carbs_g']
        total_protein += nut['protein_g']
        total_fat += nut['fat_g']
        total_fiber += nut['fiber_g']
        qty_str = f'{qty:g} g'
        summary_parts.append(f'{food.name} ({qty_str})')

    rounded_cal = round(total_cal)
    if rounded_cal > 5000:
        raise ValidationError('Total calories for a single meal cannot exceed 5000 kcal.')

    summary_name = ' + '.join(summary_parts)
    if len(summary_name) > 200:
        summary_name = summary_name[:197].rstrip(' +') + '…'

    return {
        'items': computed_items,
        'default_name': summary_name,
        'totals': {
            'calories': rounded_cal,
            'carbs_g': round(total_carbs, 1),
            'protein_g': round(total_protein, 1),
            'fat_g': round(total_fat, 1),
            'fiber_g': round(total_fiber, 1),
        },
    }
