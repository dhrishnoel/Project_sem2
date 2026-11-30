"""User-facing views: landing page, authentication, sessions, cookies and the
personal dashboard / trackers.  Admin views live in admin_views.py.
"""
import json
import re
from datetime import date, datetime, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from . import analytics, cycle as cycle_tools, food_search, nutrition_tips, stats
from .forms import (GoalsForm, HealthRecordForm, MealForm, MenstrualCycleForm, MenstrualSymptomForm,
                    OnboardingForm, RoleLoginForm, SignupForm, UserProfileForm, WorkoutForm)
from .models import FoodItem, HealthRecord, Meal, MealItem, MenstrualCycle, MenstrualSymptom, Workout
from .permissions import ADMIN, USER, admin_required, get_role, user_required

# ===========================================================================
#  COOKIE HELPERS
# ===========================================================================
REMEMBER_COOKIE = 'remembered_username'
LAST_LOGIN_COOKIE = 'last_login_at'
THEME_COOKIE = 'theme'


def set_cookie(response, name, value, max_age=None, httponly=False):
    """CREATE / UPDATE a cookie.  Calling it again with the same name overwrites it."""
    response.set_cookie(
        name, value,
        max_age=max_age,          # seconds until it expires; None = deleted when browser closes
        path='/',
        samesite='Lax',
        httponly=httponly,        # True = JavaScript cannot read it
    )


def delete_cookie(response, name):
    """DELETE a cookie (Django sends it back already-expired)."""
    response.delete_cookie(name, path='/', samesite='Lax')


# ===========================================================================
#  SESSION HELPERS
# ===========================================================================
def start_session(request, user, remember=False):
    """Create the server-side session for a freshly authenticated user."""
    login(request, user)                       # Django: stores _auth_user_id in the session
    s = request.session
    s['user_id'] = user.pk                     # our own copies, handy to show / demo
    s['username'] = user.username
    s['role'] = get_role(user)
    s['login_time'] = timezone.now().isoformat()
    s['visit_count'] = 0                       # the refresh counter starts at zero
    # Remember me  -> session survives browser restarts (7 days)
    # Otherwise    -> expires when the browser is closed
    s.set_expiry(settings.SESSION_COOKIE_AGE if remember else 0)


def count_visit(request):
    """Increase the per-session refresh counter (stored server-side)."""
    request.session['visit_count'] = request.session.get('visit_count', 0) + 1
    return request.session['visit_count']


def session_panel(request):
    """Everything the 'Your session' card shows."""
    s = request.session
    login_time = s.get('login_time')
    return {
        'visit_count': s.get('visit_count', 0),
        'user_id': s.get('user_id'),
        'username': s.get('username'),
        'role': s.get('role'),
        'key_preview': (s.session_key or '')[:8] + '…',
        'login_time': timezone.localtime(timezone.datetime.fromisoformat(login_time)) if login_time else None,
        'expires': s.get_expiry_date(),
        'browser_close': s.get_expire_at_browser_close(),
    }


def last_login_display(request):
    """Read the last_login_at cookie and turn '2026-11-23T18:10' into '23 Nov 2026, 18:10'."""
    raw = request.COOKIES.get(LAST_LOGIN_COOKIE)
    try:
        return datetime.fromisoformat(raw).strftime('%d %b %Y, %H:%M') if raw else None
    except ValueError:
        return None


def safe_next(request, default):
    nxt = request.POST.get('next') or request.GET.get('next')
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        return nxt
    return default


def dashboard_url_for(user):
    return 'admin_dashboard' if get_role(user) == ADMIN else 'user_dashboard'


# ===========================================================================
#  PUBLIC PAGES + AUTHENTICATION
# ===========================================================================
def landing(request):
    """The first page every visitor sees (no login needed)."""
    return render(request, 'tracker/index.html', {
        'totals': stats.site_totals(),
        'last_login': last_login_display(request),   # reading a cookie
    })


@login_required
def home(request):
    """Send a logged-in person to the dashboard that matches their role."""
    role = get_role(request.user)
    if role is None:
        return render(request, 'tracker/access_denied.html', status=403)
    return redirect(dashboard_url_for(request.user))


def signup(request):
    if request.user.is_authenticated:
        return redirect('home')
    if request.method == 'POST':
        form = SignupForm(request.POST)
        if form.is_valid():
            user = form.save()
            user_group, _ = Group.objects.get_or_create(name='User')
            user.groups.add(user_group)
            start_session(request, user)
            messages.success(request, 'Welcome! Your account is ready - let us set up your health profile.')
            response = redirect('onboarding')
            set_cookie(response, LAST_LOGIN_COOKIE, timezone.localtime().strftime('%Y-%m-%dT%H:%M'),
                       max_age=settings.REMEMBER_USERNAME_COOKIE_AGE)
            return response
    else:
        form = SignupForm()
    return render(request, 'tracker/signup.html', {'form': form})


def user_login(request):
    if request.user.is_authenticated:
        return redirect('home')

    remembered = request.COOKIES.get(REMEMBER_COOKIE, '')        # READ the cookie
    if request.method == 'POST':
        form = RoleLoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            actual = get_role(user)
            wanted = form.cleaned_data['login_as']
            remember = form.cleaned_data['remember_me']

            if actual is None:
                return render(request, 'tracker/access_denied.html', status=403)
            if actual != wanted:
                form.add_error(None, 'This account is a%s %s account. Please choose "%s" above.' % (
                    'n' if actual == ADMIN else '',
                    'administrator' if actual == ADMIN else 'user',
                    'Administrator' if actual == ADMIN else 'User'))
            else:
                start_session(request, user, remember)
                response = redirect(safe_next(request, dashboard_url_for(user)))
                if remember:
                    # Only the USERNAME is remembered - never the password.
                    set_cookie(response, REMEMBER_COOKIE, user.username,
                               max_age=settings.REMEMBER_USERNAME_COOKIE_AGE, httponly=True)
                else:
                    delete_cookie(response, REMEMBER_COOKIE)
                set_cookie(response, LAST_LOGIN_COOKIE, timezone.localtime().strftime('%Y-%m-%dT%H:%M'),
                           max_age=settings.REMEMBER_USERNAME_COOKIE_AGE)
                return response
    else:
        form = RoleLoginForm(initial={'username': remembered, 'remember_me': bool(remembered)})

    return render(request, 'tracker/login.html', {
        'form': form,
        'next': request.GET.get('next', ''),
        'last_login': last_login_display(request),
    })


@require_POST
def user_logout(request):
    logout(request)                            # flushes the session: DB row + sessionid cookie gone
    messages.info(request, 'You have been logged out and your session was destroyed.')
    return redirect('login')


# ===========================================================================
#  COOKIE CENTER  (create / read / update / delete demo)
# ===========================================================================
MANAGEABLE_COOKIES = {
    THEME_COOKIE: 'Your colour theme (light or dark)',
    REMEMBER_COOKIE: 'Username filled in on the login page (Remember me)',
    LAST_LOGIN_COOKIE: 'When you last logged in on this browser',
}
DEMO_COOKIE_RE = re.compile(r'^demo_[a-z0-9_]{1,20}$')
LIFETIMES = {'session': None, 'minute': 60, 'hour': 3600, 'day': 86400, 'month': 2592000, 'year': 31536000}
SYSTEM_COOKIES = {
    'sessionid': 'Django session key. HttpOnly, so JavaScript cannot read it. Delete it by logging out.',
    'csrftoken': 'Protects forms against cross-site request forgery.',
}


def cookie_center(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        name = request.POST.get('name', '').strip()
        value = request.POST.get('value', '').strip()[:100]
        response = redirect('cookies')

        def allowed(n):
            return n in MANAGEABLE_COOKIES or DEMO_COOKIE_RE.match(n)

        if action in ('create', 'update'):
            if not allowed(name):
                messages.error(request, 'Cookie names must be theme, remembered_username, last_login_at, '
                                        'or demo_<letters/numbers>.')
            elif name == THEME_COOKIE and value not in ('light', 'dark'):
                messages.error(request, 'Theme must be "light" or "dark".')
            elif not value:
                messages.error(request, 'Please enter a value.')
            else:
                age = LIFETIMES.get(request.POST.get('lifetime'), settings.THEME_COOKIE_AGE)
                set_cookie(response, name, value, max_age=age, httponly=(name == REMEMBER_COOKIE))
                verb = 'created' if action == 'create' else 'updated'
                messages.success(request, f'Cookie "{name}" {verb}.')
        elif action == 'delete':
            if allowed(name):
                delete_cookie(response, name)
                messages.success(request, f'Cookie "{name}" deleted.')
        elif action == 'clear_all':
            for n in request.COOKIES:
                if allowed(n):
                    delete_cookie(response, n)
            messages.success(request, 'All preference cookies cleared. Your login session was not affected.')
        return response

    rows = []
    for n, v in request.COOKIES.items():
        if n in SYSTEM_COOKIES:
            rows.append({'name': n, 'value': v[:6] + '…(hidden)', 'purpose': SYSTEM_COOKIES[n], 'editable': False})
        elif n in MANAGEABLE_COOKIES:
            rows.append({'name': n, 'value': v, 'purpose': MANAGEABLE_COOKIES[n], 'editable': True})
        elif DEMO_COOKIE_RE.match(n):
            rows.append({'name': n, 'value': v, 'purpose': 'Your own demo cookie', 'editable': True})
    return render(request, 'tracker/cookies.html', {'rows': rows, 'lifetimes': list(LIFETIMES)})


# ===========================================================================
#  USER DASHBOARD
# ===========================================================================
@user_required
def user_dashboard(request):
    visits = count_visit(request)
    today = stats.day_summary(request.user)
    overview = stats.health_overview(request.user, 7)
    month_rows = stats.series(request.user, 30)
    weights = [{'label': r['label'], 'weight': r['weight']} for r in month_rows if r['weight'] is not None]
    profile = today['profile']
    return render(request, 'tracker/user_dashboard.html', {
        'visits': visits,
        'session': session_panel(request),
        't': today,
        'goals_met': stats.goals_met(today),
        'ov': overview,
        'week_rows': overview['rows'],
        'recent': HealthRecord.objects.filter(user=request.user).order_by('-date')[:5],
        'chart': [{'label': r['label'], 'steps': r['steps'], 'water': r['water'], 'sleep': r['sleep']}
                  for r in overview['rows']],
        'weight_chart': weights,
        'weight_latest': weights[-1]['weight'] if weights else profile.weight_kg,
        'weight_change': round(weights[-1]['weight'] - weights[0]['weight'], 1) if len(weights) >= 2 else None,
        'announcements': stats.active_announcements(),
        'cycle': stats.cycle_summary(request.user, profile),
        'needs_onboarding': not profile.onboarding_completed,
        'consistency_text': analytics.CONSISTENCY_EXPLANATION,
    })


@user_required
def onboarding(request):
    """First-time setup (also reachable later): who you are + what you want to track."""
    user_profile = stats.get_profile(request.user)
    if request.method == 'POST':
        if request.POST.get('skip'):
            user_profile.onboarding_completed = True
            user_profile.save(update_fields=['onboarding_completed'])
            messages.info(request, 'You can complete your health profile at any time from "My profile".')
            return redirect('user_dashboard')
        form = OnboardingForm(request.POST, instance=user_profile)
        if form.is_valid():
            saved = form.save(commit=False)
            saved.onboarding_completed = True
            saved.save()
            messages.success(request, 'Your health profile is saved. You can change it any time from "My profile".')
            return redirect('user_dashboard')
    else:
        form = OnboardingForm(instance=user_profile)
    return render(request, 'tracker/onboarding.html', {'form': form})


# ===========================================================================
#  WEEKLY / MONTHLY REPORTS  (analysis, trends, consistency)
# ===========================================================================
@user_required
def reports(request):
    view = request.GET.get('range', 'weekly')
    if view not in ('weekly', 'monthly'):
        view = 'weekly'
    ov = stats.health_overview(request.user, 7 if view == 'weekly' else 30)
    chart = {
        'labels': [r['label'] for r in ov['rows']],
        'steps': [r['steps'] for r in ov['rows']], 'prev_steps': [r['steps'] for r in ov['prev_rows']],
        'sleep': [r['sleep'] for r in ov['rows']], 'prev_sleep': [r['sleep'] for r in ov['prev_rows']],
        'water': [r['water'] for r in ov['rows']], 'prev_water': [r['water'] for r in ov['prev_rows']],
        'steps_goal': ov['goals']['steps'], 'sleep_goal': ov['goals']['sleep'], 'water_goal': ov['goals']['water'],
        'week_labels': [w['label'] for w in ov['weekly_scores']], 'week_scores': [w['score'] for w in ov['weekly_scores']],
    }
    return render(request, 'tracker/reports.html', {
        'view': view, 'ov': ov, 'chart': chart,
        'period_label': 'week' if view == 'weekly' else 'month',
        'consistency_text': analytics.CONSISTENCY_EXPLANATION, 'disclaimer': analytics.DISCLAIMER,
        'range_start': ov['rows'][0]['date'], 'range_end': ov['rows'][-1]['date'],
    })


# ===========================================================================
#  MENSTRUAL CYCLE TRACKING  (optional / opt-in)
# ===========================================================================
def _parse_month(raw):
    try:
        y, m = (int(x) for x in raw.split('-'))
        if 2000 <= y <= 2100 and 1 <= m <= 12:
            return y, m
    except (ValueError, AttributeError):
        pass
    t = timezone.localdate()
    return t.year, t.month


@user_required
def cycle_page(request):
    profile_obj = stats.get_profile(request.user)
    feature_on = stats.cycle_enabled()
    tracking = profile_obj.track_menstrual_cycle and feature_on
    ctx = {'feature_on': feature_on, 'tracking': tracking, 'disclaimer': cycle_tools.CYCLE_DISCLAIMER}
    if not tracking:
        return render(request, 'tracker/cycle.html', ctx)

    period_form = MenstrualCycleForm(user=request.user)
    symptom_form = MenstrualSymptomForm(user=request.user, initial={'date': timezone.localdate()})
    if request.method == 'POST':
        which = request.POST.get('form_name')
        if which == 'period':
            period_form = MenstrualCycleForm(request.POST, user=request.user)
            if period_form.is_valid():
                period_form.save()
                messages.success(request, 'Period saved.')
                return redirect('cycle')
        elif which == 'symptom':
            symptom_form = MenstrualSymptomForm(request.POST, user=request.user)
            if symptom_form.is_valid():
                symptom_form.save()
                messages.success(request, 'Symptom saved.')
                return redirect('cycle')

    today = timezone.localdate()
    cycles = list(MenstrualCycle.objects.filter(user=request.user))              # newest first
    pred = cycle_tools.predict([c.period_start for c in cycles], {c.period_start: c.period_end for c in cycles},
                               profile_obj.avg_cycle_length, profile_obj.avg_period_length, today=today)

    # --- calendar data
    year, month = _parse_month(request.GET.get('month', ''))
    period_days = set()
    for c in cycles:
        end = c.period_end or min(today, c.period_start + timedelta(days=pred['period_length'] - 1 if pred else 4))
        period_days |= cycle_tools.days_between(c.period_start, max(end, c.period_start))
    predicted_days = set()
    if pred:
        for k in range(3):                              # the next three estimated periods
            start = pred['next_start'] + timedelta(days=k * pred['cycle_length'])
            predicted_days |= cycle_tools.days_between(start, start + timedelta(days=pred['period_length'] - 1))
    symptom_days = set(MenstrualSymptom.objects.filter(user=request.user, date__year=year, date__month=month)
                       .values_list('date', flat=True))
    first = date(year, month, 1)
    prev_month = (first - timedelta(days=1)).strftime('%Y-%m')
    next_month = (first + timedelta(days=32)).replace(day=1).strftime('%Y-%m')

    # --- history with derived cycle length / period duration
    history = []
    for i, c in enumerate(cycles):
        later = cycles[i - 1] if i > 0 else None       # list is newest first -> the NEXT period is at i-1
        history.append({
            'c': c,
            'duration': (c.period_end - c.period_start).days + 1 if c.period_end else None,
            'cycle_length': (later.period_start - c.period_start).days if later else None,
        })
    ctx.update({
        'form_period': period_form, 'form_symptom': symptom_form, 'pred': pred, 'profile': profile_obj,
        'grid': cycle_tools.month_grid(year, month, period_days, predicted_days, symptom_days, today),
        'month_label': first.strftime('%B %Y'), 'prev_month': prev_month, 'next_month': next_month,
        'history': history, 'symptoms': MenstrualSymptom.objects.filter(user=request.user)[:15],
    })
    return render(request, 'tracker/cycle.html', ctx)


@require_POST
@user_required
def cycle_toggle(request):
    p = stats.get_profile(request.user)
    p.track_menstrual_cycle = not p.track_menstrual_cycle
    p.save(update_fields=['track_menstrual_cycle'])
    messages.success(request, 'Cycle tracking turned %s. Your saved entries are kept.' % ('on' if p.track_menstrual_cycle else 'off'))
    return redirect('cycle')


@require_POST
@user_required
def cycle_delete(request, id):
    get_object_or_404(MenstrualCycle, id=id, user=request.user).delete()
    messages.success(request, 'Period entry deleted.')
    return redirect('cycle')


@require_POST
@user_required
def symptom_delete(request, id):
    get_object_or_404(MenstrualSymptom, id=id, user=request.user).delete()
    messages.success(request, 'Symptom deleted.')
    return redirect('cycle')


@require_POST
@user_required
def add_water(request):
    """Quick-add water to TODAY's record (creating it if needed)."""
    try:
        ml = int(request.POST.get('ml', 0))
    except ValueError:
        ml = 0
    if not 1 <= ml <= 3000:
        messages.error(request, 'Please choose a water amount between 1 and 3000 ml.')
        return redirect('user_dashboard')
    record, created = HealthRecord.objects.get_or_create(user=request.user, date=timezone.localdate())
    record.water = round(min(10, record.water + ml / 1000), 2)
    record.save()
    messages.success(request, f'Added {ml} ml of water. Today: {record.water} L.')
    return redirect('user_dashboard')


@user_required
def profile(request):
    user_profile = stats.get_profile(request.user)
    form = UserProfileForm(instance=user_profile)
    goals_form = GoalsForm(instance=user_profile)
    if request.method == 'POST':
        if request.POST.get('form_name') == 'goals':
            goals_form = GoalsForm(request.POST, instance=user_profile)
            if goals_form.is_valid():
                goals_form.save()
                messages.success(request, 'Daily goals updated.')
                return redirect('profile')
        else:
            form = UserProfileForm(request.POST, request.FILES, instance=user_profile)
            if form.is_valid():
                form.save()
                messages.success(request, 'Profile saved.')
                return redirect('user_dashboard')
    return render(request, 'tracker/profile.html', {'form': form, 'goals_form': goals_form, 'profile': user_profile})


# ===========================================================================
#  DAILY LOG  (water / sleep / steps / mood)  -  existing pages, improved
# ===========================================================================
@user_required
def tracker_page(request):
    initial = {'date': timezone.localdate(), 'water': 0, 'sleep': 8, 'steps': 0, 'mood': 3}
    if request.method == 'POST':
        form = HealthRecordForm(request.POST, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Daily log saved.')
            return redirect('save')
    else:
        form = HealthRecordForm(initial=initial, user=request.user)
    records = HealthRecord.objects.filter(user=request.user).order_by('-date')[:7]
    return render(request, 'tracker/tracker.html', {'form': form, 'records': records})


@user_required
def save_page(request):
    """READ: the user's full history (only THEIR rows - filter(user=request.user))."""
    records = HealthRecord.objects.filter(user=request.user).order_by('-date')
    return render(request, 'tracker/save.html', {'records': records})


@user_required
def tips(request):
    user_profile = stats.get_profile(request.user)
    analysis = nutrition_tips.analyze_user_nutrition(request.user, user_profile, days=7)
    return render(request, 'tracker/tips.html', {
        'profile': user_profile,
        'analysis': analysis,
        'spotlights': nutrition_tips.NUTRIENT_SPOTLIGHTS,
        'meal_ideas': nutrition_tips.MEAL_IDEAS,
        'disclaimer': nutrition_tips.NUTRITION_DISCLAIMER,
    })


@user_required
def update_record(request, id):
    # user=request.user means another user's id returns 404 - never their data.
    record = get_object_or_404(HealthRecord, id=id, user=request.user)
    if request.method == 'POST':
        form = HealthRecordForm(request.POST, instance=record, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Record updated.')
            return redirect('save')
    else:
        form = HealthRecordForm(instance=record, user=request.user)
    return render(request, 'tracker/update.html', {'form': form, 'record': record})


@require_POST
@user_required
def delete_record(request, id):
    get_object_or_404(HealthRecord, id=id, user=request.user).delete()
    messages.success(request, 'Record deleted.')
    return redirect('save')


# ===========================================================================
#  WORKOUTS and MEALS
# ===========================================================================
@user_required
def workouts(request, id=None):
    instance = get_object_or_404(Workout, id=id, user=request.user) if id else None
    if request.method == 'POST':
        form = WorkoutForm(request.POST, instance=instance, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Workout saved.')
            return redirect('workouts')
    else:
        form = WorkoutForm(instance=instance, user=request.user, initial={'date': timezone.localdate()})
    items = Workout.objects.filter(user=request.user)[:40]
    return render(request, 'tracker/workouts.html', {
        'form': form, 'items': items, 'editing': instance, 't': stats.day_summary(request.user)})


@require_POST
@user_required
def delete_workout(request, id):
    get_object_or_404(Workout, id=id, user=request.user).delete()
    messages.success(request, 'Workout deleted.')
    return redirect('workouts')


@require_GET
@user_required
def food_search_api(request):
    q = request.GET.get('q', '').strip()[:100]
    category = request.GET.get('category', '').strip()
    try:
        limit = min(30, max(1, int(request.GET.get('limit', 20))))
    except ValueError:
        limit = 20
    foods = food_search.search_foods(query=q, category=category, limit=limit)
    return JsonResponse({'foods': [f.as_dict() for f in foods]})


def _serialize_meal_items(meal):
    """Build JSON-serializable builder items for an existing Meal."""
    if not meal:
        return []
    out = []
    for item in meal.items.select_related('food'):
        if item.food:
            d = item.food.as_dict()
            d['quantity_g'] = item.quantity_g
            out.append(d)
    return out


def _popular_foods(limit=12):
    """Quick-pick everyday staples shown before the user starts typing."""
    preferred = [
        'Cooked White Rice', 'Kerala Matta Red Rice (Cooked)', 'Wheat Chapati / Roti',
        'Plain Dosa', 'Idli', 'Puttu (Steamed Rice Puttu)', 'Appam (Palappam)',
        'Sambar', 'Dal Tadka (Cooked Toor Dal)', 'Kerala Fish Curry (Meen Curry)',
        'Boiled Egg', 'Banana',
    ]
    by_name = {f.name: f for f in FoodItem.objects.filter(name__in=preferred)}
    ordered = [by_name[n] for n in preferred if n in by_name]
    if len(ordered) < limit:
        seen = {f.pk for f in ordered}
        ordered.extend(FoodItem.objects.exclude(pk__in=seen)[:limit - len(ordered)])
    return [f.as_dict() for f in ordered[:limit]]


@user_required
def meals(request, id=None):
    instance = get_object_or_404(Meal, id=id, user=request.user) if id else None
    today = timezone.localdate()
    meal_errors = []
    builder_date = (instance.date if instance else today).isoformat()
    builder_meal_type = instance.meal_type if instance else Meal.MealType.BREAKFAST
    builder_meal_name = instance.name if instance else ''
    initial_items = _serialize_meal_items(instance)
    form = MealForm(instance=instance, user=request.user, initial={'date': today})

    if request.method == 'POST':
        if 'items_json' in request.POST:
            raw_date = (request.POST.get('date') or '').strip()
            builder_date = raw_date or builder_date
            builder_meal_type = (request.POST.get('meal_type') or '').strip()
            builder_meal_name = (request.POST.get('meal_name') or '').strip()
            raw_items_json = request.POST.get('items_json', '[]')

            try:
                parsed_date = date.fromisoformat(raw_date)
            except ValueError:
                parsed_date = None
                meal_errors.append('Please choose a valid meal date.')
            if parsed_date and parsed_date > today:
                meal_errors.append('The date cannot be in the future.')
            if builder_meal_type not in Meal.MealType.values:
                meal_errors.append('Please choose Breakfast, Lunch, Dinner, or Snack.')

            computed = None
            try:
                computed = food_search.parse_and_compute_meal_items(raw_items_json)
            except ValidationError as exc:
                meal_errors.extend(exc.messages)

            if computed:
                # Preserve the user's added items in the builder if another validation fails.
                initial_items = [
                    dict(item['food'].as_dict(), quantity_g=item['quantity_g'])
                    for item in computed['items']
                ]

            if not meal_errors and computed and parsed_date:
                final_name = (builder_meal_name or computed['default_name'])[:200]
                meal_obj = instance or Meal(user=request.user)
                meal_obj.date = parsed_date
                meal_obj.meal_type = builder_meal_type
                meal_obj.name = final_name
                meal_obj.calories = computed['totals']['calories']
                meal_obj.carbs_g = computed['totals']['carbs_g']
                meal_obj.protein_g = computed['totals']['protein_g']
                meal_obj.fat_g = computed['totals']['fat_g']
                meal_obj.fiber_g = computed['totals']['fiber_g']

                try:
                    meal_obj.full_clean()
                except ValidationError as exc:
                    for errs in exc.message_dict.values():
                        meal_errors.extend(errs)
                else:
                    with transaction.atomic():
                        meal_obj.save()
                        meal_obj.items.all().delete()
                        MealItem.objects.bulk_create([
                            MealItem(
                                meal=meal_obj,
                                food=item['food'],
                                food_name=item['food_name'],
                                quantity_g=item['quantity_g'],
                                calories=item['calories'],
                                carbs_g=item['carbs_g'],
                                protein_g=item['protein_g'],
                                fat_g=item['fat_g'],
                                fiber_g=item['fiber_g'],
                            )
                            for item in computed['items']
                        ])
                    messages.success(
                        request,
                        f'Meal saved: {meal_obj.name} ({meal_obj.calories} kcal).',
                    )
                    return redirect('meals')
        else:
            # Backward-compatible MealForm submission path
            form = MealForm(request.POST, instance=instance, user=request.user)
            if form.is_valid():
                form.save()
                messages.success(request, 'Meal saved.')
                return redirect('meals')
            for errs in form.errors.values():
                meal_errors.extend(errs)

    items = Meal.objects.filter(user=request.user).prefetch_related('items__food')[:40]
    return render(request, 'tracker/meals.html', {
        'form': form,
        'items': items,
        'editing': instance,
        't': stats.day_summary(request.user),
        'today': today,
        'meal_types': Meal.MealType.choices,
        'food_categories': FoodItem.Category.choices,
        'popular_foods': _popular_foods(),
        'initial_items': initial_items,
        'meal_errors': meal_errors,
        'builder_date': builder_date,
        'builder_meal_type': builder_meal_type,
        'builder_meal_name': builder_meal_name,
        'food_count': FoodItem.objects.count(),
    })


@require_POST
@user_required
def delete_meal(request, id):
    get_object_or_404(Meal, id=id, user=request.user).delete()
    messages.success(request, 'Meal deleted.')
    return redirect('meals')


# ===========================================================================
#  PROGRESS  (daily / weekly / monthly)
# ===========================================================================
@user_required
def progress(request):
    view = request.GET.get('range', 'weekly')
    if view not in ('daily', 'weekly', 'monthly'):
        view = 'weekly'
    ctx = {'view': view}
    if view == 'daily':
        try:
            day = date.fromisoformat(request.GET.get('date', ''))
        except ValueError:
            day = timezone.localdate()
        day = min(day, timezone.localdate())
        t = stats.day_summary(request.user, day)
        ctx.update({'t': t, 'day': day, 'goals_met': stats.goals_met(t)})
    else:
        p = stats.period_stats(request.user, 7 if view == 'weekly' else 30)
        ctx.update({'p': p, 'chart': [
            {k: r[k] for k in ('label', 'steps', 'water', 'sleep', 'calories_in', 'calories_burned', 'minutes')}
            for r in p['rows']]})
    return render(request, 'tracker/progress.html', ctx)
