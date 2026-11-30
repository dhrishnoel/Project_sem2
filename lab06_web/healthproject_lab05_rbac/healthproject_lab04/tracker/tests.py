"""Automated tests - each test class matches an item in the Lab 06 checklist.

Run them with:   python manage.py test
"""
from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import admin_views, analytics, cycle as cycle_tools
from .models import (AdminAuditLog, Announcement, FoodItem, HealthRecord, Meal, MealItem, MenstrualCycle,
                     MenstrualSymptom, TrackerCategory, UserProfile, Workout)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])   # fast hashing, tests only
class BaseCase(TestCase):
    def setUp(self):
        self.user_group, _ = Group.objects.get_or_create(name='User')
        self.admin_group, _ = Group.objects.get_or_create(name='Admin')
        self.alice = self.make('alice', self.user_group)
        self.bob = self.make('bob', self.user_group)
        self.admin = self.make('manager', self.admin_group)
        self.today = timezone.localdate()
        self.alice_record = HealthRecord.objects.create(user=self.alice, date=self.today, water=2, sleep=8, steps=5111, mood=4)
        self.bob_record = HealthRecord.objects.create(user=self.bob, date=self.today, water=1.5, sleep=7, steps=3222, mood=3)

    def make(self, name, group):
        u = User.objects.create_user(name, f'{name}@example.com', 'secure-password-1')
        u.groups.add(group)
        return u

    def login(self, name, role='user', remember=False):
        data = {'username': name, 'password': 'secure-password-1', 'login_as': role}
        if remember:
            data['remember_me'] = 'on'
        return self.client.post(reverse('login'), data)


class LandingAndLoginPageTests(BaseCase):
    def test_root_is_landing_page_not_login(self):
        r = self.client.get('/')
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Activities logged')
        self.assertContains(r, 'Meals tracked')
        self.assertContains(r, 'Water intake records')
        self.assertNotContains(r, 'name="password"')

    def test_landing_has_nav_links(self):
        r = self.client.get('/')
        for text in ('Home', 'About', 'Features', 'Login'):
            self.assertContains(r, f'>{text}</a>')

    def test_login_page_is_separate(self):
        r = self.client.get(reverse('login'))
        self.assertContains(r, 'name="password"')

    def test_landing_stats_are_real_counts(self):
        Workout.objects.create(user=self.alice, date=self.today, activity_type='yoga', title='Y', duration_minutes=20, calories_burned=80)
        r = self.client.get('/')
        self.assertEqual(r.context['totals']['workouts'], 1)
        self.assertEqual(r.context['totals']['water_records'], 2)


class RoleLoginTests(BaseCase):
    def test_admin_login_goes_to_admin_dashboard(self):
        r = self.login('manager', 'admin')
        self.assertRedirects(r, reverse('admin_dashboard'))

    def test_user_login_goes_to_user_dashboard(self):
        r = self.login('alice')
        self.assertRedirects(r, reverse('user_dashboard'))

    def test_wrong_role_choice_is_rejected(self):
        r = self.login('alice', 'admin')
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'user account')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_wrong_password(self):
        r = self.client.post(reverse('login'), {'username': 'alice', 'password': 'nope', 'login_as': 'user'})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_superuser_counts_as_admin(self):
        User.objects.create_superuser('root', 'r@example.com', 'secure-password-1')
        r = self.client.post(reverse('login'), {'username': 'root', 'password': 'secure-password-1', 'login_as': 'admin'})
        self.assertRedirects(r, reverse('admin_dashboard'))

    def test_deactivated_user_cannot_login(self):
        self.alice.is_active = False
        self.alice.save()
        self.login('alice')
        self.assertNotIn('_auth_user_id', self.client.session)


class AuthorizationTests(BaseCase):
    def test_protected_pages_require_login(self):
        for name in ('user_dashboard', 'admin_dashboard', 'tracker', 'save', 'workouts', 'meals', 'progress', 'profile'):
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 302, name)
            self.assertIn(reverse('login'), r['Location'], name)

    def test_user_cannot_open_admin_pages(self):
        self.login('alice')
        self.assertEqual(self.client.get(reverse('admin_dashboard')).status_code, 403)
        self.assertEqual(self.client.get(reverse('admin_user_detail', args=[self.bob.id])).status_code, 403)
        self.assertEqual(self.client.post(reverse('delete_user', args=[self.bob.id])).status_code, 403)
        self.assertTrue(User.objects.filter(pk=self.bob.pk).exists())

    def test_admin_cannot_use_user_pages(self):
        self.login('manager', 'admin')
        self.assertEqual(self.client.get(reverse('user_dashboard')).status_code, 403)
        self.assertEqual(self.client.get(reverse('tracker')).status_code, 403)

    def test_user_only_sees_own_records(self):
        self.login('alice')
        r = self.client.get(reverse('save'))
        self.assertContains(r, '5111')
        self.assertNotContains(r, '3222')

    def test_user_cannot_edit_or_delete_another_users_record(self):
        self.login('alice')
        self.assertEqual(self.client.get(reverse('update', args=[self.bob_record.id])).status_code, 404)
        self.assertEqual(self.client.post(reverse('update', args=[self.bob_record.id]), {}).status_code, 404)
        self.assertEqual(self.client.post(reverse('delete', args=[self.bob_record.id])).status_code, 404)
        self.assertTrue(HealthRecord.objects.filter(pk=self.bob_record.pk).exists())

    def test_user_cannot_touch_another_users_workout_or_meal(self):
        w = Workout.objects.create(user=self.bob, date=self.today, activity_type='yoga', title='Y', duration_minutes=20, calories_burned=80)
        m = Meal.objects.create(user=self.bob, date=self.today, meal_type='lunch', name='Rice', calories=500)
        self.login('alice')
        self.assertEqual(self.client.get(reverse('edit_workout', args=[w.id])).status_code, 404)
        self.assertEqual(self.client.post(reverse('delete_workout', args=[w.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse('edit_meal', args=[m.id])).status_code, 404)
        self.assertEqual(self.client.post(reverse('delete_meal', args=[m.id])).status_code, 404)

    def test_new_records_ignore_a_forged_user_field(self):
        self.login('alice')
        d = self.today - timedelta(days=3)
        self.client.post(reverse('workouts'), {'date': d, 'activity_type': 'yoga', 'title': 'Forged', 'duration_minutes': 20,
                                               'calories_burned': 50, 'user': self.bob.id})
        self.assertEqual(Workout.objects.get(title='Forged').user, self.alice)


class AdminFeatureTests(BaseCase):
    def test_admin_sees_totals(self):
        Meal.objects.create(user=self.alice, date=self.today, meal_type='lunch', name='Rice', calories=500)
        self.login('manager', 'admin')
        r = self.client.get(reverse('admin_dashboard'))
        t = r.context['totals']
        self.assertEqual((t['users'], t['active_users'], t['blocked_users']), (2, 2, 0))
        self.assertEqual(t['meals'], 1)
        self.assertEqual(t['total_records'], 3)          # 2 daily logs + 1 meal
        self.assertEqual(t['today_records'], 3)
        self.assertEqual(t['new_this_week'], 2)

    def test_blocked_count_and_charts(self):
        self.bob.is_active = False
        self.bob.save()
        self.login('manager', 'admin')
        r = self.client.get(reverse('admin_dashboard'))
        self.assertEqual((r.context['totals']['active_users'], r.context['totals']['blocked_users']), (1, 1))
        self.assertEqual(sum(r.context['reg_chart']['values']), 2)
        self.assertEqual(len(r.context['reg_chart']['labels']), 30)
        self.assertIn('Steps', r.context['usage_chart']['labels'])

    def test_no_approve_reject_anywhere(self):
        self.login('manager', 'admin')
        for name in ('admin_dashboard', 'admin_users', 'admin_records'):
            r = self.client.get(reverse(name))
            self.assertNotContains(r, 'Approve')
            self.assertNotContains(r, 'Reject')

    def test_user_list_search_and_status_filter(self):
        self.login('manager', 'admin')
        r = self.client.get(reverse('admin_users'))
        self.assertEqual([x['u'].username for x in r.context['user_rows']], ['alice', 'bob'])   # admins are not 'registered users'
        self.assertEqual([x['u'].username for x in self.client.get(reverse('admin_users'), {'q': 'ali'}).context['user_rows']], ['alice'])
        self.bob.is_active = False
        self.bob.save()
        self.assertEqual([x['u'].username for x in self.client.get(reverse('admin_users'), {'status': 'blocked'}).context['user_rows']], ['bob'])
        self.assertEqual([x['u'].username for x in self.client.get(reverse('admin_users'), {'status': 'active'}).context['user_rows']], ['alice'])
        self.assertEqual(self.client.get(reverse('admin_users'), {'status': '<script>'}).status_code, 200)

    def test_user_list_shows_record_counts(self):
        Workout.objects.create(user=self.alice, date=self.today, activity_type='gym', title='Lift', duration_minutes=30, calories_burned=100)
        self.login('manager', 'admin')
        rows = {x['u'].username: x['records'] for x in self.client.get(reverse('admin_users')).context['user_rows']}
        self.assertEqual(rows, {'alice': 2, 'bob': 1})

    def test_admin_user_detail_hides_health_values_until_revealed(self):
        self.login('manager', 'admin')
        url = reverse('admin_user_detail', args=[self.alice.id])
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, '5111')
        self.assertEqual(AdminAuditLog.objects.count(), 0)
        r = self.client.post(url, {'reveal': '1'})
        self.assertContains(r, '5111')
        self.assertNotContains(r, '3222')
        self.assertEqual(AdminAuditLog.objects.filter(action='reveal_user_data', admin=self.admin).count(), 1)

    def test_admin_cannot_open_detail_of_an_admin(self):
        self.login('manager', 'admin')
        self.assertEqual(self.client.get(reverse('admin_user_detail', args=[self.admin.id])).status_code, 404)

    def test_block_activate_and_delete_user(self):
        self.login('manager', 'admin')
        self.client.post(reverse('toggle_user', args=[self.bob.id]))
        self.bob.refresh_from_db()
        self.assertFalse(self.bob.is_active)
        self.client.post(reverse('toggle_user', args=[self.bob.id]))
        self.bob.refresh_from_db()
        self.assertTrue(self.bob.is_active)
        self.client.post(reverse('delete_user', args=[self.bob.id]))
        self.assertFalse(User.objects.filter(pk=self.bob.pk).exists())
        self.assertFalse(HealthRecord.objects.filter(pk=self.bob_record.pk).exists())   # cascade
        self.assertTrue(AdminAuditLog.objects.filter(action='delete_user').exists())

    def test_delete_needs_confirmation_page_first(self):
        self.login('manager', 'admin')
        r = self.client.get(reverse('delete_user', args=[self.bob.id]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Yes, delete permanently')
        self.assertTrue(User.objects.filter(pk=self.bob.pk).exists())

    def test_toggle_requires_post(self):
        self.login('manager', 'admin')
        self.assertEqual(self.client.get(reverse('toggle_user', args=[self.bob.id])).status_code, 405)

    def test_admin_cannot_delete_self_or_other_admins(self):
        self.login('manager', 'admin')
        self.assertEqual(self.client.post(reverse('delete_user', args=[self.admin.id])).status_code, 404)
        self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())

    def test_admin_shows_online_users(self):
        c2 = self.client_class()
        c2.post(reverse('login'), {'username': 'alice', 'password': 'secure-password-1', 'login_as': 'user'})
        self.login('manager', 'admin')
        r = self.client.get(reverse('admin_users'))
        online = {x['u'].username: x['online'] for x in r.context['user_rows']}
        self.assertTrue(online['alice'])
        self.assertFalse(online['bob'])
        self.assertEqual(self.client.get(reverse('admin_dashboard')).context['online_count'], 1)


class AdminRecordsTests(BaseCase):
    def setUp(self):
        super().setUp()
        self.login('manager', 'admin')

    def test_values_hidden_until_reveal(self):
        r = self.client.get(reverse('admin_records'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['total'], 2)
        self.assertNotContains(r, '5111')
        r = self.client.post(reverse('admin_records'), {'reveal': '1'})
        self.assertContains(r, '5111')
        self.assertTrue(AdminAuditLog.objects.filter(action='reveal_records').exists())

    def test_filters(self):
        Workout.objects.create(user=self.alice, date=self.today, activity_type='gym', title='Lift', duration_minutes=30, calories_burned=100)
        url = reverse('admin_records')
        self.assertEqual(self.client.get(url, {'user': 'bob'}).context['total'], 1)
        self.assertEqual(self.client.get(url, {'category': 'fitness'}).context['total'], 1)
        self.assertEqual(self.client.get(url, {'category': 'hydration'}).context['total'], 2)
        old = self.today - timedelta(days=30)
        self.assertEqual(self.client.get(url, {'date_to': old.isoformat()}).context['total'], 0)
        self.assertEqual(self.client.get(url, {'date_from': self.today.isoformat()}).context['total'], 3)
        for junk in ({'date_from': 'nope'}, {'category': '<x>'}, {'user': "'; DROP TABLE x;--"}, {'page': 'abc'}):
            self.assertEqual(self.client.get(url, junk).status_code, 200)

    def test_flagged_entries_and_legacy_records(self):
        spam = self.make('test_bot', self.user_group)
        empty = HealthRecord.objects.create(user=spam, date=self.today)
        legacy = HealthRecord.objects.create(user=None, date=self.today - timedelta(days=9), water=1, sleep=1, steps=77, mood=1)
        r = self.client.get(reverse('admin_records'), {'flagged': '1'})
        owners = {(x['user'].username if x['user'] else None) for x in r.context['page'].object_list}
        self.assertEqual(owners, {'test_bot', None})
        self.assertContains(self.client.get(reverse('admin_records')), 'Unassigned legacy record')

    def test_only_flagged_entries_can_be_deleted(self):
        spam = self.make('test_bot', self.user_group)
        empty = HealthRecord.objects.create(user=spam, date=self.today)
        self.client.post(reverse('delete_record', args=['log', self.alice_record.id]))
        self.assertTrue(HealthRecord.objects.filter(pk=self.alice_record.pk).exists())     # valid data is protected
        r = self.client.get(reverse('delete_record', args=['log', empty.id]))
        self.assertContains(r, 'Yes, delete this entry')
        self.assertTrue(HealthRecord.objects.filter(pk=empty.pk).exists())                 # GET never deletes
        self.client.post(reverse('delete_record', args=['log', empty.id]))
        self.assertFalse(HealthRecord.objects.filter(pk=empty.pk).exists())
        self.assertTrue(AdminAuditLog.objects.filter(action='delete_record').exists())

    def test_implausible_values_are_flagged(self):
        w = Workout.objects.create(user=self.alice, date=self.today, activity_type='gym', title='Odd', duration_minutes=500, calories_burned=100)
        self.assertIn('Implausible values', admin_views.flags_for('workout', w))

    def test_menstrual_data_is_never_listed(self):
        period_day = self.today - timedelta(days=3)
        MenstrualCycle.objects.create(user=self.alice, period_start=period_day)
        r = self.client.post(reverse('admin_records'), {'reveal': '1'})
        self.assertEqual(r.context['total'], 2)
        self.assertNotIn('menstrual-tracking', [c.slug for c in r.context['categories']])
        self.assertNotIn('Menstrual', [row['category'] for row in r.context['page'].object_list])
        self.assertNotContains(r, period_day.strftime('%d %b %Y'))


class AdminCategoryTests(BaseCase):
    def setUp(self):
        super().setUp()
        self.login('manager', 'admin')

    def test_default_categories_seeded(self):
        self.assertEqual(TrackerCategory.objects.filter(is_system=True).count(), 6)
        self.assertEqual(self.client.get(reverse('admin_categories')).status_code, 200)

    def test_add_edit_and_delete_custom_category_keeps_records(self):
        r = self.client.post(reverse('admin_categories'), {'name': 'Mindfulness', 'description': 'Meditation', 'is_active': 'on'})
        self.assertRedirects(r, reverse('admin_categories'))
        cat = TrackerCategory.objects.get(name='Mindfulness')
        self.assertEqual(cat.slug, 'mindfulness')
        self.client.post(reverse('edit_category', args=[cat.id]), {'name': 'Mindful', 'description': 'x', 'is_active': 'on'})
        cat.refresh_from_db()
        self.assertEqual(cat.name, 'Mindful')
        before = HealthRecord.objects.count()
        self.assertContains(self.client.get(reverse('delete_category', args=[cat.id])), 'NOT deleted')
        self.assertTrue(TrackerCategory.objects.filter(pk=cat.pk).exists())
        self.client.post(reverse('delete_category', args=[cat.id]))
        self.assertFalse(TrackerCategory.objects.filter(pk=cat.pk).exists())
        self.assertEqual(HealthRecord.objects.count(), before)

    def test_duplicate_and_blank_names_rejected(self):
        r = self.client.post(reverse('admin_categories'), {'name': 'sleep', 'is_active': 'on'})
        self.assertContains(r, 'already exists')
        r = self.client.post(reverse('admin_categories'), {'name': '!!!', 'is_active': 'on'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(TrackerCategory.objects.count(), 6)

    def test_system_category_cannot_be_deleted(self):
        cat = TrackerCategory.objects.get(slug='sleep')
        self.client.post(reverse('delete_category', args=[cat.id]))
        self.assertTrue(TrackerCategory.objects.filter(pk=cat.pk).exists())

    def test_toggle_category(self):
        cat = TrackerCategory.objects.get(slug='hydration')
        self.client.post(reverse('toggle_category', args=[cat.id]))
        cat.refresh_from_db()
        self.assertFalse(cat.is_active)
        self.assertNotIn('hydration', [c.slug for c in self.client.get(reverse('admin_records')).context['categories']])


class AdminAnnouncementTests(BaseCase):
    def test_announcement_lifecycle_shows_on_user_dashboard(self):
        self.login('manager', 'admin')
        r = self.client.post(reverse('admin_announcements'), {'title': 'Maintenance tonight', 'message': 'Short downtime at 10pm.', 'level': 'warning', 'is_active': 'on'})
        self.assertRedirects(r, reverse('admin_announcements'))
        a = Announcement.objects.get()
        self.assertEqual(a.created_by, self.admin)
        self.client.post(reverse('edit_announcement', args=[a.id]), {'title': 'Maintenance moved', 'message': 'Now at 11pm.', 'level': 'info', 'is_active': 'on'})
        c2 = self.client_class()
        c2.post(reverse('login'), {'username': 'alice', 'password': 'secure-password-1', 'login_as': 'user'})
        self.assertContains(c2.get(reverse('user_dashboard')), 'Maintenance moved')
        self.client.post(reverse('toggle_announcement', args=[a.id]))
        self.assertNotContains(c2.get(reverse('user_dashboard')), 'Maintenance moved')
        self.client.post(reverse('toggle_announcement', args=[a.id]))
        self.assertContains(c2.get(reverse('user_dashboard')), 'Maintenance moved')
        self.client.post(reverse('delete_announcement', args=[a.id]))
        self.assertFalse(Announcement.objects.exists())

    def test_announcement_validation(self):
        self.login('manager', 'admin')
        r = self.client.post(reverse('admin_announcements'), {'title': 'ab', 'message': 'x', 'level': 'info'})
        self.assertEqual(r.status_code, 200)
        r = self.client.post(reverse('admin_announcements'), {'title': 'Valid title', 'message': '', 'level': 'info'})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Announcement.objects.exists())

    def test_html_in_announcement_is_escaped(self):
        Announcement.objects.create(title='Hi there', message='<script>alert(1)</script>')
        self.login('alice')
        self.assertNotContains(self.client.get(reverse('user_dashboard')), '<script>alert(1)</script>')


class AdminSettingsAndSecurityTests(BaseCase):
    def test_all_admin_pages_forbidden_for_users_and_anonymous(self):
        urls = [reverse(n) for n in ('admin_dashboard', 'admin_users', 'admin_records', 'admin_categories', 'admin_announcements', 'admin_settings')]
        urls += [reverse('admin_user_detail', args=[self.bob.id]), reverse('delete_user', args=[self.bob.id]),
                 reverse('delete_record', args=['log', self.bob_record.id])]
        for u in urls:
            self.assertEqual(self.client.get(u).status_code, 302, u)               # not logged in -> login page
        self.login('alice')
        for u in urls:
            self.assertEqual(self.client.get(u).status_code, 403, u)
        self.assertEqual(self.client.post(reverse('toggle_user', args=[self.bob.id])).status_code, 403)
        self.assertTrue(User.objects.get(pk=self.bob.pk).is_active)

    def test_admin_cannot_use_new_user_pages(self):
        self.login('manager', 'admin')
        for n in ('reports', 'cycle', 'onboarding'):
            self.assertEqual(self.client.get(reverse(n)).status_code, 403, n)

    def test_admin_profile_and_password(self):
        self.login('manager', 'admin')
        self.client.post(reverse('admin_settings'), {'form_name': 'profile', 'first_name': 'Ada', 'last_name': 'Min', 'email': 'ada@example.com'})
        self.admin.refresh_from_db()
        self.assertEqual((self.admin.first_name, self.admin.email), ('Ada', 'ada@example.com'))
        r = self.client.post(reverse('admin_settings'), {'form_name': 'profile', 'first_name': 'A', 'last_name': 'B', 'email': 'ALICE@example.com'})
        self.assertContains(r, 'Another account already uses this email')
        self.client.post(reverse('admin_settings'), {'form_name': 'password', 'old_password': 'secure-password-1',
                                                      'new_password1': 'another-Strong-pw-77', 'new_password2': 'another-Strong-pw-77'})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password('another-Strong-pw-77'))
        self.assertEqual(self.client.get(reverse('admin_dashboard')).status_code, 200)    # still logged in
        self.assertTrue(AdminAuditLog.objects.filter(action='change_password').exists())

    def test_wrong_old_password_rejected(self):
        self.login('manager', 'admin')
        self.client.post(reverse('admin_settings'), {'form_name': 'password', 'old_password': 'wrong',
                                                      'new_password1': 'another-Strong-pw-77', 'new_password2': 'another-Strong-pw-77'})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password('secure-password-1'))


class HealthDataTests(BaseCase):
    def setUp(self):
        super().setUp()
        self.login('alice')
        self.day = self.today - timedelta(days=2)

    def test_daily_log_saved_for_right_user(self):
        r = self.client.post(reverse('tracker'), {'date': self.day, 'water': 2.5, 'sleep': 7.5, 'steps': 9000, 'mood': 4})
        self.assertRedirects(r, reverse('save'))
        rec = HealthRecord.objects.get(date=self.day, steps=9000)
        self.assertEqual(rec.user, self.alice)

    def test_duplicate_daily_log_blocked(self):
        r = self.client.post(reverse('tracker'), {'date': self.today, 'water': 1, 'sleep': 1, 'steps': 1, 'mood': 3})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'already have a daily log')
        self.assertEqual(HealthRecord.objects.filter(user=self.alice, date=self.today).count(), 1)

    def test_same_date_allowed_for_different_users(self):
        # bob already has a record today and alice has one too (set up) - the DB allowed both
        self.assertEqual(HealthRecord.objects.filter(date=self.today).count(), 2)

    def test_invalid_values_blocked(self):
        for bad in ({'water': 50}, {'sleep': 30}, {'steps': -5}, {'mood': 9}, {'date': self.today + timedelta(days=1)}):
            data = {'date': self.day, 'water': 2, 'sleep': 7, 'steps': 5000, 'mood': 3}
            data.update(bad)
            r = self.client.post(reverse('tracker'), data)
            self.assertEqual(r.status_code, 200, bad)
        self.assertFalse(HealthRecord.objects.filter(date=self.day).exists())

    def test_update_changes_data(self):
        self.client.post(reverse('update', args=[self.alice_record.id]),
                         {'date': self.today, 'water': 3, 'sleep': 6, 'steps': 777, 'mood': 2})
        self.alice_record.refresh_from_db()
        self.assertEqual(self.alice_record.steps, 777)

    def test_update_cannot_collide_with_another_day(self):
        other = HealthRecord.objects.create(user=self.alice, date=self.day, water=1, sleep=1, steps=1, mood=1)
        r = self.client.post(reverse('update', args=[other.id]), {'date': self.today, 'water': 1, 'sleep': 1, 'steps': 1, 'mood': 1})
        self.assertContains(r, 'already have a daily log')

    def test_delete_record(self):
        self.client.post(reverse('delete', args=[self.alice_record.id]))
        self.assertFalse(HealthRecord.objects.filter(pk=self.alice_record.pk).exists())

    def test_delete_requires_post(self):
        self.assertEqual(self.client.get(reverse('delete', args=[self.alice_record.id])).status_code, 405)

    def test_workout_saved_and_duplicates_blocked(self):
        data = {'date': self.day, 'activity_type': 'running', 'title': 'Morning jog', 'duration_minutes': 30, 'calories_burned': 250}
        self.assertRedirects(self.client.post(reverse('workouts'), data), reverse('workouts'))
        r = self.client.post(reverse('workouts'), data)
        self.assertContains(r, 'already logged this workout')
        self.assertEqual(Workout.objects.filter(user=self.alice).count(), 1)

    def test_workout_validation(self):
        r = self.client.post(reverse('workouts'), {'date': self.day, 'activity_type': 'running', 'title': 'x', 'duration_minutes': 0, 'calories_burned': 10})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Workout.objects.count(), 0)

    def test_workout_edit(self):
        w = Workout.objects.create(user=self.alice, date=self.day, activity_type='yoga', title='Flow', duration_minutes=20, calories_burned=60)
        self.client.post(reverse('edit_workout', args=[w.id]), {'date': self.day, 'activity_type': 'yoga', 'title': 'Flow', 'duration_minutes': 45, 'calories_burned': 120})
        w.refresh_from_db()
        self.assertEqual(w.duration_minutes, 45)
        self.assertEqual(Workout.objects.count(), 1)

    def test_meal_saved_with_macros_and_duplicates_blocked(self):
        data = {'date': self.day, 'meal_type': 'lunch', 'name': 'Rice and dal', 'calories': 600, 'carbs_g': 90, 'protein_g': 20, 'fat_g': 12}
        self.client.post(reverse('meals'), data)
        m = Meal.objects.get(user=self.alice)
        self.assertEqual((m.carbs_g, m.protein_g, m.fat_g), (90, 20, 12))
        self.assertContains(self.client.post(reverse('meals'), data), 'already logged this meal')

    def test_meal_delete(self):
        m = Meal.objects.create(user=self.alice, date=self.day, meal_type='lunch', name='X', calories=100)
        self.client.post(reverse('delete_meal', args=[m.id]))
        self.assertEqual(Meal.objects.count(), 0)

    def test_add_water_creates_and_accumulates(self):
        HealthRecord.objects.filter(user=self.alice).delete()
        self.client.post(reverse('add_water'), {'ml': 250})
        self.client.post(reverse('add_water'), {'ml': 500})
        rec = HealthRecord.objects.get(user=self.alice, date=self.today)
        self.assertEqual(rec.water, 0.75)

    def test_add_water_rejects_junk(self):
        for bad in ('abc', '-5', '99999', ''):
            self.client.post(reverse('add_water'), {'ml': bad})
        self.alice_record.refresh_from_db()
        self.assertEqual(self.alice_record.water, 2)

    def test_water_capped_at_10_litres(self):
        for _ in range(5):
            self.client.post(reverse('add_water'), {'ml': 3000})
        self.alice_record.refresh_from_db()
        self.assertEqual(self.alice_record.water, 10)

    def test_dashboard_numbers(self):
        Meal.objects.create(user=self.alice, date=self.today, meal_type='lunch', name='Rice', calories=800, carbs_g=100, protein_g=30, fat_g=20)
        Workout.objects.create(user=self.alice, date=self.today, activity_type='gym', title='Lift', duration_minutes=30, calories_burned=250)
        r = self.client.get(reverse('user_dashboard'))
        t = r.context['t']
        self.assertEqual((t['steps'], t['water'], t['sleep']), (5111, 2, 8))
        self.assertEqual(t['water_remaining'], 0.5)
        self.assertEqual(t['steps_pct'], 64)
        self.assertEqual(t['sleep_pct'], 100)
        self.assertEqual((t['calories_in'], t['calories_burned'], t['active_minutes']), (800, 250, 30))
        self.assertEqual(r.context['goals_met'], 2)            # sleep + active minutes

    def test_dashboard_never_includes_other_users_numbers(self):
        Workout.objects.create(user=self.bob, date=self.today, activity_type='gym', title='Bobs', duration_minutes=99, calories_burned=999)
        r = self.client.get(reverse('user_dashboard'))
        self.assertEqual(r.context['t']['calories_burned'], 0)
        self.assertNotContains(r, '3222')

    def test_progress_views(self):
        for rng in ('daily', 'weekly', 'monthly', 'bogus'):
            self.assertEqual(self.client.get(reverse('progress'), {'range': rng}).status_code, 200)
        self.assertEqual(self.client.get(reverse('progress'), {'range': 'daily', 'date': 'garbage'}).status_code, 200)
        r = self.client.get(reverse('progress'), {'range': 'weekly'})
        self.assertEqual(len(r.context['p']['rows']), 7)
        self.assertEqual(len(self.client.get(reverse('progress'), {'range': 'monthly'}).context['p']['rows']), 30)

    def test_profile_and_goals_saved(self):
        r = self.client.post(reverse('profile'), {'full_name': 'Alice Example', 'age': 25, 'gender': UserProfile.Gender.FEMALE})
        self.assertRedirects(r, reverse('user_dashboard'))
        p = UserProfile.objects.get(user=self.alice)
        self.assertEqual((p.full_name, p.age), ('Alice Example', 25))
        self.client.post(reverse('profile'), {'form_name': 'goals', 'water_goal': 3, 'sleep_goal': 7, 'steps_goal': 10000, 'calorie_goal': 2200, 'active_minutes_goal': 45})
        p.refresh_from_db()
        self.assertEqual((p.water_goal, p.steps_goal), (3, 10000))

    def test_invalid_goals_rejected(self):
        self.client.post(reverse('profile'), {'form_name': 'goals', 'water_goal': 99, 'sleep_goal': 7, 'steps_goal': 10000, 'calorie_goal': 2200, 'active_minutes_goal': 45})
        self.assertEqual(UserProfile.objects.get(user=self.alice).water_goal, 2.5)

    def test_dashboard_works_for_user_without_profile(self):
        UserProfile.objects.filter(user=self.alice).delete()
        self.assertEqual(self.client.get(reverse('user_dashboard')).status_code, 200)
        self.assertTrue(UserProfile.objects.filter(user=self.alice).exists())


class SignupTests(BaseCase):
    def test_signup_creates_user_group_and_session(self):
        r = self.client.post(reverse('signup'), {'username': 'newbie', 'email': 'n@example.com', 'password1': 'a-long-secret-99', 'password2': 'a-long-secret-99'})
        self.assertRedirects(r, reverse('onboarding'))
        u = User.objects.get(username='newbie')
        self.assertTrue(u.groups.filter(name='User').exists())
        self.assertEqual(self.client.session['role'], 'user')

    def test_duplicate_email_rejected(self):
        r = self.client.post(reverse('signup'), {'username': 'other', 'email': 'ALICE@example.com', 'password1': 'a-long-secret-99', 'password2': 'a-long-secret-99'})
        self.assertContains(r, 'already exists')
        self.assertFalse(User.objects.filter(username='other').exists())


class OpenRedirectTests(BaseCase):
    def test_next_parameter_only_follows_local_urls(self):
        r = self.client.post(reverse('login'), {'username': 'alice', 'password': 'secure-password-1', 'login_as': 'user', 'next': 'https://evil.example/'})
        self.assertRedirects(r, reverse('user_dashboard'))


# ===========================================================================
#  Enhancement tests: onboarding, cycle tracking, reports, analytics
# ===========================================================================
class OnboardingTests(BaseCase):
    FULL = {'full_name': 'Alice Example', 'age': 26, 'gender': 'female', 'height_cm': 165, 'weight_kg': 60.5,
            'fitness_goal': 'improve_fitness', 'activity_level': 'light', 'avg_cycle_length': 29, 'avg_period_length': 4}

    def test_banner_until_completed(self):
        self.login('alice')
        self.assertContains(self.client.get(reverse('user_dashboard')), 'Finish your health profile')
        self.client.post(reverse('onboarding'), self.FULL)
        self.assertNotContains(self.client.get(reverse('user_dashboard')), 'Finish your health profile')

    def test_onboarding_saves_profile_and_never_assumes_cycle_tracking(self):
        self.login('alice')
        r = self.client.post(reverse('onboarding'), self.FULL)               # gender female, checkbox NOT ticked
        self.assertRedirects(r, reverse('user_dashboard'))
        p = UserProfile.objects.get(user=self.alice)
        self.assertEqual((p.height_cm, p.weight_kg, p.fitness_goal, p.activity_level), (165, 60.5, 'improve_fitness', 'light'))
        self.assertTrue(p.onboarding_completed)
        self.assertFalse(p.track_menstrual_cycle)

    def test_any_gender_can_opt_in_to_cycle_tracking(self):
        self.login('bob')
        data = dict(self.FULL, gender='prefer_not_to_say', track_menstrual_cycle='on')
        self.client.post(reverse('onboarding'), data)
        self.assertTrue(UserProfile.objects.get(user=self.bob).track_menstrual_cycle)

    def test_required_and_invalid_fields(self):
        self.login('alice')
        for bad in ({'gender': ''}, {'age': ''}, {'height_cm': 10}, {'weight_kg': 900}, {'avg_cycle_length': 5}, {'fitness_goal': 'fly'}):
            r = self.client.post(reverse('onboarding'), dict(self.FULL, **bad))
            self.assertEqual(r.status_code, 200, bad)
        self.assertFalse(UserProfile.objects.get(user=self.alice).onboarding_completed)

    def test_empty_cycle_lengths_fall_back_to_defaults(self):
        self.login('alice')
        self.client.post(reverse('onboarding'), dict(self.FULL, avg_cycle_length='', avg_period_length=''))
        p = UserProfile.objects.get(user=self.alice)
        self.assertEqual((p.avg_cycle_length, p.avg_period_length), (28, 5))

    def test_skip(self):
        self.login('alice')
        self.client.post(reverse('onboarding'), {'skip': '1'})
        self.assertTrue(UserProfile.objects.get(user=self.alice).onboarding_completed)

    def test_preferences_can_be_changed_later_from_profile(self):
        self.login('alice')
        self.client.post(reverse('onboarding'), dict(self.FULL, track_menstrual_cycle='on'))
        self.client.post(reverse('profile'), dict(self.FULL))                  # checkbox missing = switched off
        self.assertFalse(UserProfile.objects.get(user=self.alice).track_menstrual_cycle)

    def test_weight_in_daily_log(self):
        self.login('alice')
        d = self.today - timedelta(days=3)
        self.client.post(reverse('tracker'), {'date': d, 'water': 2, 'sleep': 7, 'steps': 4000, 'mood': 3, 'weight_kg': 61.2})
        self.assertEqual(HealthRecord.objects.get(user=self.alice, date=d).weight_kg, 61.2)
        r = self.client.post(reverse('tracker'), {'date': self.today - timedelta(days=4), 'water': 2, 'sleep': 7, 'steps': 4000, 'mood': 3, 'weight_kg': 5})
        self.assertEqual(r.status_code, 200)


class CycleTrackingTests(BaseCase):
    def setUp(self):
        super().setUp()
        self.login('alice')

    def enable(self):
        self.client.post(reverse('cycle_toggle'))

    def test_off_by_default_and_entries_ignored(self):
        r = self.client.get(reverse('cycle'))
        self.assertFalse(r.context['tracking'])
        self.client.post(reverse('cycle'), {'form_name': 'period', 'period_start': self.today - timedelta(days=5)})
        self.assertFalse(MenstrualCycle.objects.exists())
        self.assertIsNone(self.client.get(reverse('user_dashboard')).context['cycle'])

    def test_toggle_on_log_period_and_prediction(self):
        self.enable()
        for start in (56, 28, 0):
            r = self.client.post(reverse('cycle'), {'form_name': 'period', 'period_start': self.today - timedelta(days=start),
                                                     'period_end': self.today - timedelta(days=start) + timedelta(days=4) if start else ''})
            self.assertRedirects(r, reverse('cycle'))
        r = self.client.get(reverse('cycle'))
        pred = r.context['pred']
        self.assertEqual((pred['cycle_length'], pred['period_length']), (28, 5))
        self.assertEqual(pred['next_start'], self.today + timedelta(days=28))
        self.assertContains(r, 'not medically guaranteed')
        self.assertEqual(len(r.context['history']), 3)
        self.assertIsNotNone(self.client.get(reverse('user_dashboard')).context['cycle'])

    def test_validation(self):
        self.enable()
        url = reverse('cycle')
        bad = [{'period_start': self.today + timedelta(days=2)},
               {'period_start': self.today - timedelta(days=5), 'period_end': self.today - timedelta(days=9)},
               {'period_start': self.today - timedelta(days=40), 'period_end': self.today - timedelta(days=2)}]
        for b in bad:
            self.assertEqual(self.client.post(url, dict(b, form_name='period')).status_code, 200, b)
        self.assertFalse(MenstrualCycle.objects.exists())
        ok = {'form_name': 'period', 'period_start': self.today - timedelta(days=5)}
        self.client.post(url, ok)
        self.assertEqual(self.client.post(url, ok).status_code, 200)                 # duplicate start date
        self.assertEqual(MenstrualCycle.objects.count(), 1)

    def test_symptoms(self):
        self.enable()
        self.client.post(reverse('cycle'), {'form_name': 'symptom', 'date': self.today, 'symptom': 'cramps', 'severity': 2})
        self.assertEqual(MenstrualSymptom.objects.get().severity, 2)
        r = self.client.post(reverse('cycle'), {'form_name': 'symptom', 'date': self.today, 'symptom': 'cramps', 'severity': 1})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(MenstrualSymptom.objects.count(), 1)

    def test_calendar_and_month_param(self):
        self.enable()
        self.client.post(reverse('cycle'), {'form_name': 'period', 'period_start': self.today - timedelta(days=2)})
        for m in ('', 'garbage', '2026-13', '2026-02'):
            self.assertEqual(self.client.get(reverse('cycle'), {'month': m}).status_code, 200, m)
        flat = [d for w in self.client.get(reverse('cycle')).context['grid'] for d in w]
        self.assertTrue(any(d['period'] for d in flat))

    def test_users_cannot_touch_each_others_cycle_data(self):
        self.enable()
        self.client.post(reverse('cycle'), {'form_name': 'period', 'period_start': self.today - timedelta(days=2)})
        cid = MenstrualCycle.objects.get().id
        self.client.logout()
        self.login('bob')
        self.assertEqual(self.client.post(reverse('cycle_delete', args=[cid])).status_code, 404)
        self.assertTrue(MenstrualCycle.objects.filter(pk=cid).exists())

    def test_turning_off_keeps_entries(self):
        self.enable()
        self.client.post(reverse('cycle'), {'form_name': 'period', 'period_start': self.today - timedelta(days=2)})
        self.client.post(reverse('cycle_toggle'))
        self.assertEqual(MenstrualCycle.objects.count(), 1)
        self.assertFalse(self.client.get(reverse('cycle')).context['tracking'])

    def test_admin_can_switch_the_feature_off_for_everyone(self):
        self.enable()
        TrackerCategory.objects.filter(slug='menstrual-tracking').update(is_active=False)
        self.assertFalse(self.client.get(reverse('cycle')).context['feature_on'])
        self.assertIsNone(self.client.get(reverse('user_dashboard')).context['cycle'])

    def test_delete_period_and_symptom(self):
        self.enable()
        self.client.post(reverse('cycle'), {'form_name': 'period', 'period_start': self.today - timedelta(days=2)})
        self.client.post(reverse('cycle'), {'form_name': 'symptom', 'date': self.today, 'symptom': 'fatigue', 'severity': 1})
        self.client.post(reverse('cycle_delete', args=[MenstrualCycle.objects.get().id]))
        self.client.post(reverse('symptom_delete', args=[MenstrualSymptom.objects.get().id]))
        self.assertEqual((MenstrualCycle.objects.count(), MenstrualSymptom.objects.count()), (0, 0))


class ReportAndDashboardTests(BaseCase):
    def setUp(self):
        super().setUp()
        self.login('alice')

    def fill(self, offset, steps, n=7):
        for i in range(n):
            d = self.today - timedelta(days=offset + i)
            HealthRecord.objects.get_or_create(user=self.alice, date=d, defaults={'steps': steps, 'water': 2.5, 'sleep': 8, 'mood': 3})

    def test_report_pages_load(self):
        for rng in ('weekly', 'monthly', 'bogus', ''):
            self.assertEqual(self.client.get(reverse('reports'), {'range': rng}).status_code, 200, rng)
        self.assertEqual(len(self.client.get(reverse('reports')).context['ov']['rows']), 7)
        self.assertEqual(len(self.client.get(reverse('reports'), {'range': 'monthly'}).context['ov']['rows']), 30)

    def test_weekly_numbers_come_from_real_records(self):
        Meal.objects.create(user=self.alice, date=self.today, meal_type='lunch', name='Rice', calories=800)
        Workout.objects.create(user=self.alice, date=self.today, activity_type='gym', title='Lift', duration_minutes=40, calories_burned=300)
        cur = self.client.get(reverse('reports')).context['ov']['current']
        self.assertEqual(cur['avg_steps'], 5111)
        self.assertEqual(cur['avg_sleep'], 8.0)
        self.assertEqual(cur['avg_water'], 2.0)
        self.assertEqual(cur['avg_calories_in'], 800)
        self.assertEqual(cur['avg_calories_burned'], round(300 / 7))
        self.assertEqual((cur['total_workout_minutes'], cur['workout_days']), (40, 1))
        self.assertEqual(cur['days_logged'], 1)
        self.assertNotEqual(cur['avg_steps'], 3222)                   # bob's data never leaks in

    def test_trend_improved_vs_previous_week(self):
        self.fill(1, 6000, n=6)          # this week (today already logged with 5111)
        self.fill(8, 3000)               # previous week
        ov = self.client.get(reverse('reports')).context['ov']
        steps = [t for t in ov['trends'] if t['key'] == 'avg_steps'][0]
        self.assertEqual(steps['verdict'], 'improved')
        self.assertEqual(steps['previous'], 3000)
        self.assertTrue(any(i['title'] == 'Step count improved' for i in ov['insights']))

    def test_no_previous_data_is_reported_as_no_data(self):
        steps = [t for t in self.client.get(reverse('reports')).context['ov']['trends'] if t['key'] == 'avg_steps'][0]
        self.assertEqual(steps['verdict'], 'no data')

    def test_dashboard_has_new_sections(self):
        r = self.client.get(reverse('user_dashboard'))
        for key in ('ov', 'weight_chart', 'announcements', 'cycle', 'needs_onboarding'):
            self.assertIn(key, r.context)
        self.assertContains(r, 'Weekly consistency')
        self.assertContains(r, 'Personalised suggestions')
        self.assertTrue(0 <= r.context['ov']['current']['consistency']['score'] <= 100)

    def test_weight_progress_card(self):
        for i, w in enumerate((70.0, 69.5)):
            HealthRecord.objects.create(user=self.alice, date=self.today - timedelta(days=5 - i * 3), weight_kg=w)
        r = self.client.get(reverse('user_dashboard'))
        self.assertEqual(r.context['weight_latest'], 69.5)
        self.assertEqual(r.context['weight_change'], -0.5)


class MigrationTests(TestCase):
    def test_models_and_migrations_agree(self):
        """If this fails, run `python manage.py makemigrations` and commit the new file."""
        try:
            call_command('makemigrations', '--check', '--dry-run', verbosity=0)
        except SystemExit:
            self.fail('Models changed without a migration: run makemigrations.')


def make_row(**kw):
    base = {'date': None, 'label': 'd', 'water': 0, 'sleep': 0, 'steps': 0, 'mood': None, 'weight': None, 'logged': False,
            'calories_in': 0, 'meal_logged': False, 'calories_burned': 0, 'minutes': 0, 'workouts': 0}
    base.update(kw)
    return base


GOALS = {'steps': 8000, 'water': 2.5, 'sleep': 8, 'minutes': 30, 'calories': 2000}


def perfect_week(**over):
    return [make_row(logged=True, water=2.5, sleep=8, steps=8000, minutes=30, workouts=1, **over) for _ in range(7)]


class AnalyticsTests(SimpleTestCase):
    """Pure-Python analytics: no database needed, so every figure can be checked by hand."""

    def test_consistency_perfect_empty_and_partial(self):
        self.assertEqual(analytics.consistency_score(perfect_week(), GOALS)['score'], 100)
        self.assertEqual(analytics.consistency_score(perfect_week(), GOALS)['days_all_met'], 7)
        self.assertEqual(analytics.consistency_score([make_row() for _ in range(7)], GOALS)['score'], 0)
        self.assertEqual(analytics.consistency_score([], GOALS)['score'], 0)
        half = [dict(r, steps=4000) for r in perfect_week()]
        res = analytics.consistency_score(half, GOALS)
        self.assertEqual(res['by_goal']['steps'], 50)
        self.assertEqual(res['score'], 88)                       # mean(50, 100, 100, 100) = 87.5 -> 88

    def test_over_achieving_is_capped(self):
        rows = [dict(r, steps=40000) for r in perfect_week()]
        self.assertEqual(analytics.consistency_score(rows, GOALS)['score'], 100)

    def test_goal_completion(self):
        rows = perfect_week()
        for r in rows[:4]:
            r['steps'] = 100
        gc = analytics.goal_completion(rows, GOALS)
        self.assertEqual((gc['met'], gc['checks'], gc['pct']), (24, 28, 86))

    def test_report_averages(self):
        rows = [make_row(logged=True, steps=6000, sleep=7, water=2, calories_in=1800, meal_logged=True, calories_burned=300, minutes=30, workouts=1)] * 2
        rows += [make_row() for _ in range(5)]
        rep = analytics.build_report(rows, GOALS)
        self.assertEqual((rep['avg_steps'], rep['avg_sleep'], rep['avg_water']), (6000, 7.0, 2.0))
        self.assertEqual(rep['avg_calories_in'], 1800)
        self.assertEqual(rep['avg_calories_burned'], round(600 / 7))
        self.assertEqual((rep['workout_days'], rep['total_workout_minutes'], rep['workouts_per_week']), (2, 60, 2.0))
        self.assertIsNone(analytics.build_report([make_row() for _ in range(7)], GOALS)['avg_steps'])

    def test_weight_average_and_change(self):
        rows = [make_row(weight=70.0), make_row(), make_row(weight=69.0)]
        rep = analytics.build_report(rows, GOALS)
        self.assertEqual((rep['avg_weight'], rep['weight_change']), (69.5, -1.0))
        self.assertEqual(analytics.weight_trend(rep, 'lose_weight')['verdict'], 'improved')
        self.assertEqual(analytics.weight_trend(rep, 'build_muscle')['verdict'], 'declined')
        self.assertEqual(analytics.weight_trend(rep, '')['verdict'], 'changed')

    def _steps_report(self, steps):
        return analytics.build_report([make_row(logged=True, steps=steps) for _ in range(7)], GOALS)

    def test_trend_verdicts(self):
        prev = self._steps_report(7000)
        pick = lambda cur: [t for t in analytics.compare_reports(cur, prev) if t['key'] == 'avg_steps'][0]
        self.assertEqual(pick(self._steps_report(7200))['verdict'], 'stable')       # +2.9 %
        self.assertEqual(pick(self._steps_report(8000))['verdict'], 'improved')     # +14.3 %
        self.assertEqual(pick(self._steps_report(5000))['verdict'], 'declined')
        self.assertEqual(pick(self._steps_report(8000))['pct'], 14.3)

    def test_calories_judged_by_closeness_to_goal(self):
        mk = lambda kcal: analytics.build_report([make_row(logged=True, meal_logged=True, calories_in=kcal) for _ in range(7)], GOALS)
        item = [t for t in analytics.compare_reports(mk(2300), mk(2600), 2000) if t['key'] == 'avg_calories_in'][0]
        self.assertEqual(item['verdict'], 'improved')                                # went DOWN toward the goal
        item = [t for t in analytics.compare_reports(mk(1500), mk(1900), 2000) if t['key'] == 'avg_calories_in'][0]
        self.assertEqual(item['verdict'], 'declined')

    def test_no_previous_data(self):
        empty = analytics.build_report([make_row() for _ in range(7)], GOALS)
        item = [t for t in analytics.compare_reports(self._steps_report(5000), empty) if t['key'] == 'avg_steps'][0]
        self.assertEqual(item['verdict'], 'no data')

    def test_insights_empty_state_and_rules(self):
        empty = analytics.build_report([make_row() for _ in range(7)], GOALS)
        out = analytics.generate_insights(empty, empty, GOALS)
        self.assertEqual([i['title'] for i in out], ['Start logging to unlock insights'])
        poor = analytics.build_report([make_row(logged=True, sleep=5.5, water=1.0, steps=3000) for _ in range(7)], GOALS)
        titles = [i['title'] for i in analytics.generate_insights(poor, poor, GOALS)]
        self.assertIn('Sleep is below the usual recommendation', titles)
        self.assertIn('Water intake is under your goal', titles)
        self.assertIn('Step goal often missed', titles)
        good = analytics.build_report(perfect_week(), GOALS)
        titles = [i['title'] for i in analytics.generate_insights(good, good, GOALS)]
        self.assertIn('Consistent with workouts', titles)
        self.assertIn('High consistency', titles)
        self.assertNotIn('Sleep is below the usual recommendation', titles)

    def test_water_drop_rule_compares_with_previous_period(self):
        mk = lambda w: analytics.build_report([make_row(logged=True, water=w, sleep=8, steps=9000) for _ in range(7)], GOALS)
        titles = [i['title'] for i in analytics.generate_insights(mk(2.3), mk(2.6), GOALS)]
        self.assertIn('Water intake has dropped', titles)

    def test_insights_never_diagnose(self):
        poor = analytics.build_report([make_row(logged=True, sleep=4, water=0.5, steps=500, calories_in=300, meal_logged=True) for _ in range(7)], GOALS)
        text = ' '.join(i['text'].lower() + i['title'].lower() for i in analytics.generate_insights(poor, poor, GOALS))
        for word in ('diagnos', 'disease', 'disorder', 'anorex', 'depress'):
            self.assertNotIn(word, text.replace('not a diagnosis', ''))

    def test_mood_sleep_pattern_needs_enough_data(self):
        rows = [make_row(logged=True, sleep=8, mood=5) for _ in range(3)] + [make_row(logged=True, sleep=5, mood=2) for _ in range(3)]
        pat = analytics.mood_sleep_pattern(rows, 8)
        self.assertEqual((pat['met_avg'], pat['missed_avg']), (5, 2))
        self.assertIsNone(analytics.mood_sleep_pattern(rows[:4], 8))

    def test_split_and_weekly_scores(self):
        rows = [make_row(label=str(i), logged=True, steps=8000, water=2.5, sleep=8, minutes=30) for i in range(28)]
        prev, cur = analytics.split_current_previous(rows, 7)
        self.assertEqual((len(prev), len(cur)), (21, 7))
        self.assertEqual([w['score'] for w in analytics.weekly_consistency(rows, GOALS)], [100, 100, 100, 100])


class CycleMathTests(SimpleTestCase):
    def test_prediction_from_history(self):
        from datetime import date
        today = date(2026, 11, 25)
        starts = [date(2026, 9, 1), date(2026, 9, 30), date(2026, 10, 29)]           # gaps 29, 29
        pred = cycle_tools.predict(starts, {date(2026, 9, 1): date(2026, 9, 5)}, today=today)
        self.assertEqual(pred['cycle_length'], 29)
        self.assertEqual(pred['period_length'], 5)
        self.assertEqual(pred['next_start'], date(2026, 11, 27))
        self.assertEqual(pred['days_until'], 2)
        self.assertEqual(pred['basis'], 'your history')

    def test_prediction_falls_back_to_profile_averages(self):
        from datetime import date
        pred = cycle_tools.predict([date(2026, 11, 1)], {}, default_cycle=30, default_period=6, today=date(2026, 11, 10))
        self.assertEqual((pred['cycle_length'], pred['period_length'], pred['basis']), (30, 6, 'your profile averages'))
        self.assertEqual(pred['next_start'], date(2026, 12, 1))
        self.assertIsNone(cycle_tools.predict([], {}))

    def test_irregular_and_outlier_gaps(self):
        from datetime import date, timedelta
        s = [date(2026, 1, 1)]
        for gap in (21, 35, 24):
            s.append(s[-1] + timedelta(days=gap))
        self.assertTrue(cycle_tools.predict(s, {}, today=date(2026, 6, 1))['irregular'])
        self.assertEqual(cycle_tools.cycle_lengths([date(2026, 1, 1), date(2026, 1, 5)]), [])      # 4-day gap ignored


class FoodDatabaseAndAutomatedMealTests(BaseCase):
    def setUp(self):
        super().setUp()
        self.login('alice')

    def test_food_catalog_seeded_with_indian_and_kerala_foods(self):
        self.assertGreaterEqual(FoodItem.objects.count(), 100)
        for name in ('Cooked White Rice', 'Wheat Chapati / Roti', 'Puttu (Steamed Rice Puttu)',
                     'Appam (Palappam)', 'Kerala Fish Curry (Meen Curry)', 'Sambar', 'Boiled Egg'):
            self.assertTrue(FoodItem.objects.filter(name=name).exists(), name)

    def test_food_search_api_supports_kerala_foods_and_alternative_spellings(self):
        url = reverse('food_search_api')
        for query, expected_sub in (
            ('rice', 'Cooked White Rice'),
            ('chapathi', 'Wheat Chapati / Roti'),
            ('porotta', 'Kerala Malabar Parotta'),
            ('biriyani', 'Chicken Biryani'),
            ('idly', 'Idli'),
            ('sambhar', 'Sambar'),
            ('omlet', 'Egg Omelette'),
            ('meen curry', 'Kerala Fish Curry (Meen Curry)'),
        ):
            r = self.client.get(url, {'q': query})
            self.assertEqual(r.status_code, 200)
            names = [f['name'] for f in r.json()['foods']]
            self.assertIn(expected_sub, names, f'Query {query!r} returned {names}')

    def test_food_search_api_category_filter_and_role_permissions(self):
        r = self.client.get(reverse('food_search_api'), {'category': 'fruits'})
        self.assertEqual(r.status_code, 200)
        foods = r.json()['foods']
        self.assertTrue(foods)
        self.assertTrue(all(f['category'] == 'fruits' for f in foods))

        self.client.logout()
        self.assertEqual(self.client.get(reverse('food_search_api'), {'q': 'rice'}).status_code, 302)
        self.login('manager', 'admin')
        self.assertEqual(self.client.get(reverse('food_search_api'), {'q': 'rice'}).status_code, 403)

    def test_meals_page_does_not_ask_for_manual_calories(self):
        r = self.client.get(reverse('meals'))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, 'name="calories"')

    def test_single_and_multi_item_meal_auto_calculation_and_daily_totals(self):
        import json
        rice = FoodItem.objects.get(name='Cooked White Rice')       # 130 kcal, 2.7 P, 28.2 C, 0.3 F, 0.4 Fib /100g
        fish = FoodItem.objects.get(name='Kerala Fish Curry (Meen Curry)')  # 115 kcal, 12.5 P, 3.5 C, 5.5 F, 0.6 Fib /100g

        payload = json.dumps([
            {'food_id': rice.id, 'quantity_g': 200},
            {'food_id': fish.id, 'quantity_g': 160},
        ])
        r = self.client.post(reverse('meals'), {
            'date': self.today.isoformat(),
            'meal_type': 'lunch',
            'meal_name': '',
            'items_json': payload,
        })
        self.assertRedirects(r, reverse('meals'))

        meal = Meal.objects.get(user=self.alice, date=self.today, meal_type='lunch')
        # 200g rice = 260 kcal; 160g fish curry = 184 kcal -> 444 kcal
        self.assertEqual(meal.calories, 444)
        self.assertEqual(meal.protein_g, 25.4)     # 5.4 + 20.0
        self.assertEqual(meal.carbs_g, 62.0)       # 56.4 + 5.6
        self.assertEqual(meal.fat_g, 9.4)          # 0.6 + 8.8
        self.assertEqual(meal.fiber_g, 1.8)        # 0.8 + 1.0
        self.assertEqual(meal.items.count(), 2)
        self.assertEqual(meal.user, self.alice)

        # Log a breakfast snack too and check daily totals
        egg = FoodItem.objects.get(name='Boiled Egg')  # 155 kcal/100g -> 100g = 155 kcal
        self.client.post(reverse('meals'), {
            'date': self.today.isoformat(),
            'meal_type': 'breakfast',
            'items_json': json.dumps([{'food_id': egg.id, 'quantity_g': 100}]),
        })
        dash = self.client.get(reverse('user_dashboard')).context['t']
        self.assertEqual(dash['calories_in'], 444 + 155)
        self.assertEqual(dash['meal_count'], 2)
        self.assertEqual(dash['fiber'], 1.8)

    def test_edit_automated_meal_recalculates_items_and_totals(self):
        import json
        dosa = FoodItem.objects.get(name='Plain Dosa')
        sambar = FoodItem.objects.get(name='Sambar')
        self.client.post(reverse('meals'), {
            'date': self.today.isoformat(),
            'meal_type': 'breakfast',
            'items_json': json.dumps([{'food_id': dosa.id, 'quantity_g': 100}]),
        })
        meal = Meal.objects.get(user=self.alice)
        self.assertEqual(meal.calories, 168)

        r = self.client.post(reverse('edit_meal', args=[meal.id]), {
            'date': self.today.isoformat(),
            'meal_type': 'breakfast',
            'meal_name': 'Dosa and Sambar',
            'items_json': json.dumps([
                {'food_id': dosa.id, 'quantity_g': 150},
                {'food_id': sambar.id, 'quantity_g': 200},
            ]),
        })
        self.assertRedirects(r, reverse('meals'))
        meal.refresh_from_db()
        # 150g dosa (252) + 200g sambar (130) = 382 kcal
        self.assertEqual(meal.calories, 382)
        self.assertEqual(meal.name, 'Dosa and Sambar')
        self.assertEqual(meal.items.count(), 2)

    def test_automated_meal_rejects_invalid_payloads(self):
        import json
        rice = FoodItem.objects.get(name='Cooked White Rice')
        for bad in (
            {'date': self.today.isoformat(), 'meal_type': 'lunch', 'items_json': '[]'},
            {'date': self.today.isoformat(), 'meal_type': 'lunch', 'items_json': json.dumps([{'food_id': rice.id, 'quantity_g': 0}])},
            {'date': (self.today + timedelta(days=1)).isoformat(), 'meal_type': 'lunch', 'items_json': json.dumps([{'food_id': rice.id, 'quantity_g': 100}])},
            {'date': self.today.isoformat(), 'meal_type': 'brunch', 'items_json': json.dumps([{'food_id': rice.id, 'quantity_g': 100}])},
        ):
            r = self.client.post(reverse('meals'), bad)
            self.assertEqual(r.status_code, 200)
        self.assertEqual(Meal.objects.filter(user=self.alice).count(), 0)


class TipsCornerNutritionTests(BaseCase):
    def setUp(self):
        super().setUp()
        self.login('alice')

    def test_tips_page_shows_general_guidance_when_sparse_data(self):
        r = self.client.get(reverse('tips'))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.context['analysis']['has_enough_data'])
        self.assertContains(r, 'Protein-rich foods')
        self.assertContains(r, 'Fiber-rich foods')
        self.assertContains(r, 'Iron-rich foods')
        self.assertContains(r, 'Calcium-rich foods')
        self.assertContains(r, 'Healthy breakfast ideas')
        self.assertContains(r, 'Smart snack alternatives')

    def test_tips_personalizes_for_low_protein_low_fiber_and_processed_foods(self):
        chips = FoodItem.objects.get(name='Salted Potato Chips')
        cola = FoodItem.objects.get(name='Cola / Carbonated Soda')
        for offset in (0, 1, 2):
            d = self.today - timedelta(days=offset)
            m = Meal.objects.create(
                user=self.alice, date=d, meal_type='snack',
                name='Chips and soda', calories=300, carbs_g=50, protein_g=3, fat_g=10, fiber_g=1,
            )
            MealItem.objects.create(
                meal=m, food=chips, food_name=chips.name, quantity_g=50,
                calories=268, carbs_g=26.5, protein_g=3.5, fat_g=17.3, fiber_g=2.2,
            )
            MealItem.objects.create(
                meal=m, food=cola, food_name=cola.name, quantity_g=330,
                calories=138.6, carbs_g=35.0, protein_g=0, fat_g=0, fiber_g=0,
            )

        r = self.client.get(reverse('tips'))
        self.assertEqual(r.status_code, 200)
        analysis = r.context['analysis']
        self.assertTrue(analysis['has_enough_data'])
        titles = [rec['title'] for rec in analysis['recommendations']]
        self.assertIn('Boost your daily protein intake', titles)
        self.assertIn('Include more fiber-rich whole foods', titles)
        self.assertIn('Gentle swaps for convenience & fried foods', titles)


class AdminProfileEmailConflictTests(BaseCase):
    def test_admin_can_update_profile_even_if_legacy_duplicate_email_exists(self):
        # Create a second superuser with the exact same email (reproducing the DB state)
        second_admin = User.objects.create_superuser('manager_legacy', 'manager@example.com', 'secure-password-1')
        self.login('manager', 'admin')

        # Updating profile while keeping own existing email (different case) must succeed
        r = self.client.post(reverse('admin_settings'), {
            'form_name': 'profile',
            'first_name': 'Dhrisya',
            'last_name': 'Boban',
            'email': 'MANAGER@example.com',
        })
        self.assertRedirects(r, reverse('admin_settings'))
        self.admin.refresh_from_db()
        self.assertEqual((self.admin.first_name, self.admin.last_name, self.admin.email),
                         ('Dhrisya', 'Boban', 'manager@example.com'))
        self.assertTrue(User.objects.filter(pk=second_admin.pk).exists())   # no records deleted

    def test_admin_cannot_change_email_to_another_users_or_other_admins_email(self):
        other_admin = User.objects.create_superuser('other_admin', 'other_admin@example.com', 'secure-password-1')
        self.login('manager', 'admin')

        r1 = self.client.post(reverse('admin_settings'), {
            'form_name': 'profile', 'first_name': 'A', 'last_name': 'B', 'email': 'ALICE@example.com',
        })
        self.assertContains(r1, 'Another account already uses this email')
        self.assertContains(r1, 'alice')

        r2 = self.client.post(reverse('admin_settings'), {
            'form_name': 'profile', 'first_name': 'A', 'last_name': 'B', 'email': 'OTHER_ADMIN@example.com',
        })
        self.assertContains(r2, 'Another account already uses this email')
        self.assertContains(r2, 'administrator account')
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.email, 'manager@example.com')
        self.assertTrue(User.objects.filter(pk=other_admin.pk).exists())
