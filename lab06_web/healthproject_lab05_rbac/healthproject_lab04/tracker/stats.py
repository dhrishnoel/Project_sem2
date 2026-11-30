"""All the number-crunching lives here so views stay short.

Everything is filtered by `user`, which is how each person only ever
sees their own data.
"""
from datetime import timedelta

from . import analytics, cycle as cycle_tools

from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.db.models import Count, Q, Sum
from django.utils import timezone

from .models import (Announcement, HealthRecord, MenstrualCycle, MenstrualSymptom, Meal, TrackerCategory,
                     UserProfile, Workout)


def get_profile(user):
    """Return the user's profile, creating an empty one on first use."""
    profile, _ = UserProfile.objects.get_or_create(
        user=user, defaults={'full_name': user.get_full_name() or user.username})
    return profile


def pct(value, goal):
    if not goal:
        return 0
    return min(100, round((value or 0) / goal * 100))


def day_summary(user, day=None):
    """Everything about one day for one user, with goal percentages."""
    day = day or timezone.localdate()
    profile = get_profile(user)
    record = HealthRecord.objects.filter(user=user, date=day).first()
    meals = Meal.objects.filter(user=user, date=day)
    workouts = Workout.objects.filter(user=user, date=day)
    m = meals.aggregate(
        c=Sum('calories'), carbs=Sum('carbs_g'), p=Sum('protein_g'), f=Sum('fat_g'), fiber=Sum('fiber_g')
    )
    w = workouts.aggregate(c=Sum('calories_burned'), mins=Sum('duration_minutes'))

    water = record.water if record else 0
    sleep = record.sleep if record else 0
    steps = record.steps if record else 0
    calories_in = m['c'] or 0
    minutes = w['mins'] or 0

    return {
        'date': day, 'record': record, 'profile': profile,
        'water': water, 'water_goal': profile.water_goal,
        'water_remaining': round(max(0, profile.water_goal - water), 2),
        'water_pct': pct(water, profile.water_goal),
        'sleep': sleep, 'sleep_goal': profile.sleep_goal, 'sleep_pct': pct(sleep, profile.sleep_goal),
        'steps': steps, 'steps_goal': profile.steps_goal, 'steps_pct': pct(steps, profile.steps_goal),
        'calories_in': calories_in, 'calorie_goal': profile.calorie_goal,
        'calories_pct': pct(calories_in, profile.calorie_goal),
        'carbs': round(m['carbs'] or 0, 1), 'protein': round(m['p'] or 0, 1),
        'fat': round(m['f'] or 0, 1), 'fiber': round(m['fiber'] or 0, 1),
        'calories_burned': w['c'] or 0,
        'active_minutes': minutes, 'active_goal': profile.active_minutes_goal,
        'active_pct': pct(minutes, profile.active_minutes_goal),
        'workout_count': workouts.count(), 'meal_count': meals.count(),
        'mood': record.mood if record else None,
    }


def goals_met(s):
    """How many of today's 4 core goals are complete (water, sleep, steps, active minutes)."""
    return sum(1 for k in ('water_pct', 'sleep_pct', 'steps_pct', 'active_pct') if s[k] >= 100)


def series(user, days):
    """One dict per day for the last `days` days (oldest first), zeros where nothing was logged."""
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    records = {r.date: r for r in HealthRecord.objects.filter(user=user, date__gte=start)}
    meals, burned, minutes, sessions, meal_days = {}, {}, {}, {}, set()
    for m in Meal.objects.filter(user=user, date__gte=start):
        meals[m.date] = meals.get(m.date, 0) + m.calories
        meal_days.add(m.date)
    for w in Workout.objects.filter(user=user, date__gte=start):
        burned[w.date] = burned.get(w.date, 0) + w.calories_burned
        minutes[w.date] = minutes.get(w.date, 0) + w.duration_minutes
        sessions[w.date] = sessions.get(w.date, 0) + 1
    out = []
    for i in range(days):
        d = start + timedelta(days=i)
        r = records.get(d)
        out.append({
            'date': d, 'label': d.strftime('%d %b'),
            'water': r.water if r else 0, 'sleep': r.sleep if r else 0,
            'steps': r.steps if r else 0, 'mood': r.mood if r else None,
            'calories_in': meals.get(d, 0), 'calories_burned': burned.get(d, 0),
            'minutes': minutes.get(d, 0), 'logged': bool(r),
            'weight': r.weight_kg if r else None,
            'meal_logged': d in meal_days, 'workouts': sessions.get(d, 0),
        })
    return out


def period_stats(user, days):
    """Averages and goal-completion counts for a period (7 = weekly, 30 = monthly)."""
    profile = get_profile(user)
    rows = series(user, days)
    logged = [r for r in rows if r['logged']]
    n = len(logged) or 1

    def avg(key, source=logged):
        return round(sum(r[key] for r in source) / n, 1) if source else 0

    return {
        'days': days, 'rows': rows, 'days_logged': len(logged),
        'avg_steps': round(avg('steps')), 'avg_water': avg('water'), 'avg_sleep': avg('sleep'),
        'total_steps': sum(r['steps'] for r in rows),
        'total_burned': sum(r['calories_burned'] for r in rows),
        'total_calories_in': sum(r['calories_in'] for r in rows),
        'total_minutes': sum(r['minutes'] for r in rows),
        'steps_days_hit': sum(1 for r in rows if r['steps'] >= profile.steps_goal),
        'water_days_hit': sum(1 for r in rows if r['water'] >= profile.water_goal),
        'sleep_days_hit': sum(1 for r in rows if r['sleep'] >= profile.sleep_goal),
    }


def site_totals():
    """Site-wide numbers for the landing page and admin dashboard."""
    regular_users = User.objects.filter(groups__name='User').distinct()
    return {
        'users': regular_users.count(),
        'workouts': Workout.objects.count(),
        'meals': Meal.objects.count(),
        'water_records': HealthRecord.objects.filter(water__gt=0).count(),
        'sleep_records': HealthRecord.objects.filter(sleep__gt=0).count(),
        'daily_logs': HealthRecord.objects.count(),
        'total_steps': HealthRecord.objects.aggregate(s=Sum('steps'))['s'] or 0,
        'total_water': round(HealthRecord.objects.aggregate(s=Sum('water'))['s'] or 0, 1),
        'total_burned': Workout.objects.aggregate(s=Sum('calories_burned'))['s'] or 0,
    }


def active_session_user_ids():
    """Decode every unexpired row of django_session and list who is logged in.

    This is a nice way to SEE sessions: each row's data is a small dict that
    contains '_auth_user_id' (and our own 'role', 'visit_count', ...).
    """
    found = {}
    for s in Session.objects.filter(expire_date__gt=timezone.now()):
        data = s.get_decoded()
        uid = data.get('_auth_user_id')
        if uid:
            found.setdefault(int(uid), []).append({
                'visits': data.get('visit_count', 0),
                'expires': s.expire_date,
            })
    return found


def recent_activity(limit=12):
    """Latest entries from every table, newest first (for the admin activity feed)."""
    items = []
    for r in HealthRecord.objects.select_related('user').exclude(user=None).order_by('-created_at')[:limit]:
        items.append((r.created_at, r.user, 'Daily log', f'{r.steps} steps, {r.water} L water, {r.sleep} h sleep'))
    for w in Workout.objects.select_related('user').order_by('-created_at')[:limit]:
        items.append((w.created_at, w.user, 'Workout', f'{w.title} - {w.duration_minutes} min, {w.calories_burned} kcal'))
    for m in Meal.objects.select_related('user').order_by('-created_at')[:limit]:
        items.append((m.created_at, m.user, m.get_meal_type_display(), f'{m.name} - {m.calories} kcal'))
    items.sort(key=lambda x: x[0], reverse=True)
    return [{'when': a, 'user': b, 'kind': c, 'text': d} for a, b, c, d in items[:limit]]


# ===========================================================================
#  Analytics glue (database -> analytics.py)
# ===========================================================================
def goals_of(profile):
    """The user's goals in the plain-dict form analytics.py expects."""
    return {'steps': profile.steps_goal, 'water': profile.water_goal, 'sleep': profile.sleep_goal,
            'minutes': profile.active_minutes_goal, 'calories': profile.calorie_goal}


def health_overview(user, days=7):
    """Current period vs the previous one, report, trends, consistency and insights.

    days=7 -> this week vs last week; days=30 -> last 30 days vs the 30 before.
    Needs only ONE series() call (2 * days of data) which is then sliced.
    """
    profile = get_profile(user)
    goals = goals_of(profile)
    rows = series(user, max(days * 2, 28))          # one query round; always >= 4 weeks for the weekly chart
    prev_rows, cur_rows = analytics.split_current_previous(rows[-days * 2:], days)
    current, previous = analytics.build_report(cur_rows, goals), analytics.build_report(prev_rows, goals)
    return {
        'profile': profile, 'goals': goals, 'days': days,
        'rows': cur_rows, 'prev_rows': prev_rows,
        'current': current, 'previous': previous,
        'trends': analytics.compare_reports(current, previous, goals['calories']),
        'weight_trend': analytics.weight_trend(current, profile.fitness_goal),
        'insights': analytics.generate_insights(current, previous, goals, cur_rows, profile.fitness_goal),
        'weekly_scores': analytics.weekly_consistency(rows[-28:], goals),
    }


def cycle_enabled():
    """Admins can switch the whole feature off by deactivating the 'Menstrual Tracking' category."""
    cat = TrackerCategory.objects.filter(slug='menstrual-tracking').first()
    return cat is None or cat.is_active


def cycle_summary(user, profile=None):
    """Prediction for the dashboard widget / cycle page (None when tracking is off)."""
    profile = profile or get_profile(user)
    if not (profile.track_menstrual_cycle and cycle_enabled()):
        return None
    cycles = list(MenstrualCycle.objects.filter(user=user))
    pred = cycle_tools.predict([c.period_start for c in cycles], {c.period_start: c.period_end for c in cycles},
                               profile.avg_cycle_length, profile.avg_period_length, today=timezone.localdate())
    return {'prediction': pred, 'count': len(cycles), 'disclaimer': cycle_tools.CYCLE_DISCLAIMER}


def active_announcements():
    return Announcement.objects.filter(is_active=True)[:5]


# ===========================================================================
#  Admin statistics (everything comes from the database)
# ===========================================================================
def regular_users():
    """Only accounts in the 'User' group (admins are not 'registered users')."""
    return User.objects.filter(groups__name='User', is_superuser=False).exclude(groups__name='Admin').distinct()


def admin_overview():
    today = timezone.localdate()
    users = regular_users()
    n_logs, n_workouts, n_meals = HealthRecord.objects.count(), Workout.objects.count(), Meal.objects.count()
    n_cycles = MenstrualCycle.objects.count() + MenstrualSymptom.objects.count()
    week_start = today - timedelta(days=6)
    return {
        'users': users.count(),
        'active_users': users.filter(is_active=True).count(),
        'blocked_users': users.filter(is_active=False).count(),
        'total_records': n_logs + n_workouts + n_meals,
        'daily_logs': n_logs, 'workouts': n_workouts, 'meals': n_meals, 'cycle_entries': n_cycles,
        'today_records': (HealthRecord.objects.filter(date=today).count() + Workout.objects.filter(date=today).count()
                          + Meal.objects.filter(date=today).count()),
        'new_this_week': users.filter(date_joined__date__gte=week_start).count(),
    }


def registrations_by_day(days=30):
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    counts = {}
    for joined in regular_users().filter(date_joined__date__gte=start).values_list('date_joined', flat=True):
        d = timezone.localtime(joined).date()
        counts[d] = counts.get(d, 0) + 1
    labels = [start + timedelta(days=i) for i in range(days)]
    return {'labels': [d.strftime('%d %b') for d in labels], 'values': [counts.get(d, 0) for d in labels]}


def feature_usage():
    """How many entries each tracking feature has, most used first (for the admin bar chart)."""
    hr = HealthRecord.objects
    usage = {
        'Steps': hr.filter(steps__gt=0).count(), 'Water': hr.filter(water__gt=0).count(),
        'Sleep': hr.filter(sleep__gt=0).count(), 'Mood': hr.count(),
        'Weight': hr.filter(weight_kg__isnull=False).count(),
        'Workouts': Workout.objects.count(), 'Meals': Meal.objects.count(),
        'Menstrual cycle': MenstrualCycle.objects.count() + MenstrualSymptom.objects.count(),
    }
    items = sorted(usage.items(), key=lambda kv: kv[1], reverse=True)
    return {'labels': [k for k, _ in items], 'values': [v for _, v in items]}
