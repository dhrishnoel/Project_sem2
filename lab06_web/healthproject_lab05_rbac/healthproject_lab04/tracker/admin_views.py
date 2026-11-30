"""Administrator area.  EVERY view here is wrapped in @admin_required (login + admin role).

Pages: overview dashboard, user management, health-records management, categories,
announcements, and admin settings.

Privacy by design
-----------------
* Lists show metadata only.  Health VALUES stay hidden until an administrator presses
  "Reveal" (a POST), and every reveal / deletion is written to AdminAuditLog.
* Menstrual-cycle data is never shown to administrators at all (only anonymous counts).
* Only entries flagged as invalid / test data can be deleted from the records page.
* All database access goes through the ORM (parameterised queries); filter inputs are
  validated before use.
"""
from datetime import date, timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import stats
from .forms import AdminProfileForm, AnnouncementForm, CategoryForm
from .models import (AdminAuditLog, Announcement, HealthRecord, MenstrualCycle, MenstrualSymptom, Meal,
                     TrackerCategory, Workout)
from .permissions import admin_required
from .stats import regular_users
from .views import count_visit, safe_next, session_panel

PAGE_SIZE = 20


def audit(request, action, detail=''):
    AdminAuditLog.objects.create(admin=request.user, action=action, detail=detail[:250])


def _page(request, items, size=PAGE_SIZE):
    return Paginator(items, size).get_page(request.GET.get('page') or 1)


def _qs_without_page(request):
    q = request.GET.copy()
    q.pop('page', None)
    return q.urlencode()


def _parse_date(raw):
    try:
        return date.fromisoformat(raw) if raw else None
    except ValueError:
        return None


# ===========================================================================
#  1. OVERVIEW DASHBOARD
# ===========================================================================
@admin_required
def admin_dashboard(request):
    visits = count_visit(request)
    today = timezone.localdate()
    days = [today - timedelta(days=i) for i in range(13, -1, -1)]

    def per_day(model):
        c = {r['date']: r['n'] for r in model.objects.filter(date__gte=days[0]).values('date').annotate(n=Count('id'))}
        return [c.get(d, 0) for d in days]

    online = stats.active_session_user_ids()
    regs = stats.registrations_by_day(30)
    return render(request, 'tracker/admin_dashboard.html', {
        'section': 'dashboard', 'visits': visits, 'session': session_panel(request),
        'totals': stats.admin_overview(),
        'online_count': regular_users().filter(pk__in=list(online.keys())).count(),
        'activity': stats.recent_activity(),
        'chart': {'labels': [d.strftime('%d %b') for d in days], 'logs': per_day(HealthRecord),
                  'workouts': per_day(Workout), 'meals': per_day(Meal)},
        'reg_chart': regs, 'usage_chart': stats.feature_usage(),
    })


# ===========================================================================
#  2. USER MANAGEMENT
# ===========================================================================
@admin_required
def admin_users(request):
    q = request.GET.get('q', '').strip()[:100]
    status = request.GET.get('status', '')
    users = regular_users().select_related('profile').annotate(
        n_logs=Count('health_records', distinct=True),
        n_workouts=Count('workouts', distinct=True),
        n_meals=Count('meals', distinct=True),
    ).order_by('username')
    if q:
        users = users.filter(Q(username__icontains=q) | Q(email__icontains=q) | Q(profile__full_name__icontains=q))
    if status == 'active':
        users = users.filter(is_active=True)
    elif status == 'blocked':
        users = users.filter(is_active=False)
    else:
        status = ''

    page = _page(request, users)
    online = stats.active_session_user_ids()
    user_rows = [{'u': u, 'online': u.pk in online, 'records': u.n_logs + u.n_workouts + u.n_meals} for u in page.object_list]
    return render(request, 'tracker/admin_users.html', {
        'section': 'users', 'user_rows': user_rows, 'page': page, 'q': q, 'status': status,
        'qs': _qs_without_page(request), 'total': page.paginator.count,
    })


@admin_required
def admin_user_detail(request, user_id):
    """Account overview.  Health values are shown only after an explicit, logged "Reveal"."""
    target = get_object_or_404(regular_users(), pk=user_id)
    revealed = request.method == 'POST' and request.POST.get('reveal') == '1'
    counts = {'logs': HealthRecord.objects.filter(user=target).count(),
              'workouts': Workout.objects.filter(user=target).count(),
              'meals': Meal.objects.filter(user=target).count()}
    last_log = HealthRecord.objects.filter(user=target).order_by('-date').values_list('date', flat=True).first()
    ctx = {
        'section': 'users', 'target': target, 'counts': counts, 'total_records': sum(counts.values()),
        'last_log': last_log, 'online': target.pk in stats.active_session_user_ids(),
        'profile_completed': getattr(getattr(target, 'profile', None), 'onboarding_completed', False),
        'revealed': revealed,
    }
    if revealed:
        audit(request, 'reveal_user_data', f'Viewed health data of {target.username} (id {target.pk})')
        today = stats.day_summary(target)
        month = stats.period_stats(target, 30)
        ctx.update({
            'profile': today['profile'], 't': today, 'goals_met': stats.goals_met(today), 'month': month,
            'chart': [{'label': r['label'], 'steps': r['steps'], 'water': r['water'], 'sleep': r['sleep'],
                       'calories_in': r['calories_in'], 'calories_burned': r['calories_burned']} for r in month['rows']],
            'records': HealthRecord.objects.filter(user=target).order_by('-date')[:15],
            'workouts': Workout.objects.filter(user=target)[:10],
            'meals': Meal.objects.filter(user=target)[:10],
        })
    return render(request, 'tracker/admin_user_detail.html', ctx)


@require_POST
@admin_required
def toggle_user(request, user_id):
    """Block / activate an account (a blocked user can no longer log in)."""
    target = get_object_or_404(regular_users(), pk=user_id)
    target.is_active = not target.is_active
    target.save(update_fields=['is_active'])
    audit(request, 'activate_user' if target.is_active else 'block_user', f'{target.username} (id {target.pk})')
    messages.success(request, f'{target.username} is now {"active" if target.is_active else "blocked"}.')
    return redirect(safe_next(request, 'admin_users'))


@admin_required
def delete_user(request, user_id):
    """GET shows a confirmation page; only a POST actually deletes."""
    target = get_object_or_404(regular_users(), pk=user_id)
    if request.method == 'POST':
        name, pk = target.username, target.pk
        n = (HealthRecord.objects.filter(user=target).count() + Workout.objects.filter(user=target).count()
             + Meal.objects.filter(user=target).count())
        target.delete()
        audit(request, 'delete_user', f'{name} (id {pk}) and {n} records')
        messages.success(request, f'User "{name}" and all of their records were deleted.')
        return redirect('admin_users')
    return render(request, 'tracker/confirm_delete.html', {
        'section': 'users', 'title': f'Delete user "{target.username}"?',
        'message': 'This permanently deletes the account and ALL of its health records, workouts, meals and cycle entries. '
                   'It cannot be undone. If you only want to stop the person logging in, use Block instead.',
        'details': [f'Email: {target.email or "-"}', f'Joined: {target.date_joined:%d %b %Y}'],
        'confirm_label': 'Yes, delete permanently', 'cancel_url': 'admin_users',
    })


# ===========================================================================
#  3. HEALTH RECORDS MANAGEMENT
# ===========================================================================
KIND_MODELS = {'log': HealthRecord, 'workout': Workout, 'meal': Meal}


def _test_owner(user):
    return bool(user) and any(w in user.username.lower() for w in ('test', 'spam'))


def flags_for(kind, r):
    """Why an entry looks invalid / like test data (computed, never stored)."""
    f = []
    if r.user_id is None:
        f.append('No owner')
    elif _test_owner(r.user):
        f.append('Test/spam account')
    if kind == 'log':
        if r.water == 0 and r.sleep == 0 and r.steps == 0 and r.weight_kg is None:
            f.append('Empty entry')
        if r.sleep > 16 or r.steps > 60000 or r.water > 6:
            f.append('Implausible values')
    elif kind == 'workout':
        if r.duration_minutes > 480 or r.calories_burned > 3000:
            f.append('Implausible values')
    elif kind == 'meal':
        if r.calories == 0:
            f.append('Empty entry')
        if r.calories > 3000:
            f.append('Implausible values')
    return f


OWNER_FLAG_Q = Q(user__isnull=True) | Q(user__username__icontains='test') | Q(user__username__icontains='spam')
FLAG_Q = {
    'log': OWNER_FLAG_Q | Q(water=0, sleep=0, steps=0, weight_kg__isnull=True) | Q(sleep__gt=16) | Q(steps__gt=60000) | Q(water__gt=6),
    'workout': OWNER_FLAG_Q | Q(duration_minutes__gt=480) | Q(calories_burned__gt=3000),
    'meal': OWNER_FLAG_Q | Q(calories=0) | Q(calories__gt=3000),
}
# which tracker category shows which kind of entry (and an extra filter for daily logs)
CATEGORY_SOURCES = {
    'fitness': [('workout', None)],
    'nutrition': [('meal', None)],
    'hydration': [('log', Q(water__gt=0))],
    'sleep': [('log', Q(sleep__gt=0))],
    'weight': [('log', Q(weight_kg__isnull=False))],
}
KIND_LABEL = {'log': 'Daily log', 'workout': 'Fitness', 'meal': 'Nutrition'}


def _summary(kind, r):
    if kind == 'log':
        extra = f' · {r.weight_kg} kg' if r.weight_kg is not None else ''
        return f'{r.water} L water · {r.sleep} h sleep · {r.steps} steps · mood {r.mood}/5{extra}'
    if kind == 'workout':
        return f'{r.title} ({r.get_activity_type_display()}) · {r.duration_minutes} min · {r.calories_burned} kcal'
    return f'{r.get_meal_type_display()}: {r.name} · {r.calories} kcal'


@admin_required
def admin_records(request):
    params = request.POST if request.method == 'POST' else request.GET
    revealed = request.method == 'POST' and params.get('reveal') == '1'
    user_q = params.get('user', '').strip()[:100]
    d_from, d_to = _parse_date(params.get('date_from')), _parse_date(params.get('date_to'))
    flagged = params.get('flagged') == '1'
    categories = list(TrackerCategory.objects.filter(is_active=True).exclude(slug='menstrual-tracking'))
    cat = params.get('category', '')
    valid_slugs = {c.slug for c in categories}
    if cat not in valid_slugs:
        cat = ''

    if cat == '':
        sources = [('log', None), ('workout', None), ('meal', None)]
    else:
        sources = CATEGORY_SOURCES.get(cat, [])            # a custom category has no linked entries

    rows = []
    for kind, extra in sources:
        qs = KIND_MODELS[kind].objects.select_related('user')
        if extra is not None:
            qs = qs.filter(extra)
        if user_q:
            qs = qs.filter(Q(user__username__icontains=user_q) | Q(user__email__icontains=user_q))
        if d_from:
            qs = qs.filter(date__gte=d_from)
        if d_to:
            qs = qs.filter(date__lte=d_to)
        if flagged:
            qs = qs.filter(FLAG_Q[kind])
        for r in qs.order_by('-date', '-id')[:300]:
            rows.append({'kind': kind, 'obj': r, 'id': r.pk, 'user': r.user, 'date': r.date,
                         'category': KIND_LABEL[kind] if not cat else dict((c.slug, c.name) for c in categories)[cat],
                         'flags': flags_for(kind, r), 'created': r.created_at})
    rows.sort(key=lambda x: (x['date'], x['created']), reverse=True)
    page = Paginator(rows, 25).get_page(params.get('page') or 1)
    for row in page.object_list:
        row['summary'] = _summary(row['kind'], row['obj']) if revealed else None
        row['deletable'] = bool(row['flags'])
    filters = {k: v for k, v in (('user', user_q), ('date_from', d_from.isoformat() if d_from else ''),
                                 ('date_to', d_to.isoformat() if d_to else ''), ('category', cat),
                                 ('flagged', '1' if flagged else ''), ('page', page.number)) if v}
    if revealed:
        audit(request, 'reveal_records', f'Revealed {len(page.object_list)} entries; filters: {filters}')
    return render(request, 'tracker/admin_records.html', {
        'section': 'records', 'page': page, 'revealed': revealed, 'categories': categories,
        'f_user': user_q, 'f_from': d_from.isoformat() if d_from else '', 'f_to': d_to.isoformat() if d_to else '',
        'f_cat': cat, 'f_flagged': flagged, 'filters': filters, 'total': page.paginator.count,
        'qs': urlencode({k: v for k, v in filters.items() if k != 'page'}),
    })


@admin_required
def delete_record(request, kind, id):
    """Only entries flagged as invalid / test data can be deleted.  GET = confirmation page."""
    model = KIND_MODELS.get(kind)
    if model is None:
        return redirect('admin_records')
    obj = get_object_or_404(model.objects.select_related('user'), pk=id)
    reasons = flags_for(kind, obj)
    if not reasons:
        messages.error(request, 'Only entries flagged as invalid or test data can be deleted here. '
                                'For anything else, block or delete the account instead.')
        return redirect('admin_records')
    owner = obj.user.username if obj.user else 'no owner'
    if request.method == 'POST':
        obj.delete()
        audit(request, 'delete_record', f'{KIND_LABEL[kind]} of {owner} dated {obj.date} ({", ".join(reasons)})')
        messages.success(request, 'Invalid entry deleted.')
        return redirect(safe_next(request, 'admin_records'))
    return render(request, 'tracker/confirm_delete.html', {
        'section': 'records', 'title': 'Delete this entry?',
        'message': 'This entry was flagged as invalid or test data. Deleting it cannot be undone.',
        'details': [f'Type: {KIND_LABEL[kind]}', f'Owner: {owner}', f'Date: {obj.date:%d %b %Y}', f'Flags: {", ".join(reasons)}'],
        'confirm_label': 'Yes, delete this entry', 'cancel_url': 'admin_records',
    })


# ===========================================================================
#  4. CATEGORY MANAGEMENT
# ===========================================================================
def _category_counts():
    hr = HealthRecord.objects
    return {'fitness': Workout.objects.count(), 'nutrition': Meal.objects.count(),
            'hydration': hr.filter(water__gt=0).count(), 'sleep': hr.filter(sleep__gt=0).count(),
            'weight': hr.filter(weight_kg__isnull=False).count(),
            'menstrual-tracking': MenstrualCycle.objects.count() + MenstrualSymptom.objects.count()}


@admin_required
def admin_categories(request):
    form = CategoryForm()
    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            cat = form.save()
            audit(request, 'create_category', cat.name)
            messages.success(request, f'Category "{cat.name}" added.')
            return redirect('admin_categories')
    counts = _category_counts()
    rows = [{'c': c, 'records': counts.get(c.slug)} for c in TrackerCategory.objects.all()]
    return render(request, 'tracker/admin_categories.html', {'section': 'categories', 'rows': rows, 'form': form})


@admin_required
def edit_category(request, id):
    cat = get_object_or_404(TrackerCategory, pk=id)
    form = CategoryForm(request.POST or None, instance=cat)
    if request.method == 'POST' and form.is_valid():
        form.save()
        audit(request, 'edit_category', cat.name)
        messages.success(request, 'Category updated.')
        return redirect('admin_categories')
    return render(request, 'tracker/admin_form.html', {
        'section': 'categories', 'title': f'Edit category "{cat.name}"', 'form': form, 'cancel_url': 'admin_categories',
        'note': 'Renaming never changes anyone\'s records: records are not stored inside categories.'})


@require_POST
@admin_required
def toggle_category(request, id):
    cat = get_object_or_404(TrackerCategory, pk=id)
    cat.is_active = not cat.is_active
    cat.save(update_fields=['is_active'])
    audit(request, 'toggle_category', f'{cat.name}: {"active" if cat.is_active else "inactive"}')
    messages.success(request, f'"{cat.name}" is now {"active" if cat.is_active else "inactive"}.')
    return redirect('admin_categories')


@admin_required
def delete_category(request, id):
    cat = get_object_or_404(TrackerCategory, pk=id)
    if cat.is_system:
        messages.error(request, f'"{cat.name}" is a built-in category and cannot be deleted. Deactivate it instead.')
        return redirect('admin_categories')
    if request.method == 'POST':
        name = cat.name
        cat.delete()                       # no foreign keys point here, so no user record can be affected
        audit(request, 'delete_category', name)
        messages.success(request, f'Category "{name}" deleted. No user records were affected.')
        return redirect('admin_categories')
    return render(request, 'tracker/confirm_delete.html', {
        'section': 'categories', 'title': f'Delete category "{cat.name}"?',
        'message': 'Only the category is removed. Users\' health records are stored separately and are NOT deleted.',
        'details': [], 'confirm_label': 'Yes, delete category', 'cancel_url': 'admin_categories',
    })


# ===========================================================================
#  5. ANNOUNCEMENTS
# ===========================================================================
@admin_required
def admin_announcements(request):
    form = AnnouncementForm(initial={'is_active': True})
    if request.method == 'POST':
        form = AnnouncementForm(request.POST)
        if form.is_valid():
            a = form.save(commit=False)
            a.created_by = request.user
            a.save()
            audit(request, 'create_announcement', a.title)
            messages.success(request, 'Announcement published.' if a.is_active else 'Announcement saved (inactive).')
            return redirect('admin_announcements')
    return render(request, 'tracker/admin_announcements.html', {
        'section': 'announcements', 'items': Announcement.objects.select_related('created_by'), 'form': form})


@admin_required
def edit_announcement(request, id):
    a = get_object_or_404(Announcement, pk=id)
    form = AnnouncementForm(request.POST or None, instance=a)
    if request.method == 'POST' and form.is_valid():
        form.save()
        audit(request, 'edit_announcement', a.title)
        messages.success(request, 'Announcement updated.')
        return redirect('admin_announcements')
    return render(request, 'tracker/admin_form.html', {
        'section': 'announcements', 'title': 'Edit announcement', 'form': form, 'cancel_url': 'admin_announcements'})


@require_POST
@admin_required
def toggle_announcement(request, id):
    a = get_object_or_404(Announcement, pk=id)
    a.is_active = not a.is_active
    a.save(update_fields=['is_active', 'updated_at'])
    audit(request, 'toggle_announcement', f'{a.title}: {"active" if a.is_active else "inactive"}')
    messages.success(request, f'Announcement is now {"active" if a.is_active else "inactive"}.')
    return redirect('admin_announcements')


@admin_required
def delete_announcement(request, id):
    a = get_object_or_404(Announcement, pk=id)
    if request.method == 'POST':
        title = a.title
        a.delete()
        audit(request, 'delete_announcement', title)
        messages.success(request, 'Announcement deleted.')
        return redirect('admin_announcements')
    return render(request, 'tracker/confirm_delete.html', {
        'section': 'announcements', 'title': f'Delete announcement "{a.title}"?',
        'message': 'It will disappear from every user dashboard. To hide it temporarily, deactivate it instead.',
        'details': [], 'confirm_label': 'Yes, delete announcement', 'cancel_url': 'admin_announcements',
    })


# ===========================================================================
#  6. ADMIN SETTINGS AND SECURITY
# ===========================================================================
@admin_required
def admin_settings(request):
    profile_form = AdminProfileForm(instance=request.user)
    password_form = PasswordChangeForm(request.user)
    if request.method == 'POST':
        if request.POST.get('form_name') == 'password':
            password_form = PasswordChangeForm(request.user, request.POST)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)          # keep this admin logged in
                audit(request, 'change_password', 'Admin changed their own password')
                messages.success(request, 'Password changed.')
                return redirect('admin_settings')
        else:
            profile_form = AdminProfileForm(request.POST, instance=request.user)
            if profile_form.is_valid():
                profile_form.save()
                audit(request, 'edit_admin_profile', f'Updated profile for {request.user.username}')
                messages.success(request, 'Profile updated.')
                return redirect('admin_settings')
    admin_accounts = User.objects.filter(Q(is_superuser=True) | Q(groups__name='Admin')).distinct().order_by('username')
    return render(request, 'tracker/admin_settings.html', {
        'section': 'settings', 'profile_form': profile_form, 'password_form': password_form,
        'log': AdminAuditLog.objects.select_related('admin')[:20],
        'admin_accounts': admin_accounts,
    })
