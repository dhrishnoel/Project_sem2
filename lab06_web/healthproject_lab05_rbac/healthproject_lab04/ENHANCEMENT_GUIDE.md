# HealthTrack – Enhancement Guide (Parts 1–7)

> **Read this first.** These changes were written by reading your project's code. The development environment used to
> write them had no Django installed, so the Django parts (views, templates, migrations, Django tests) were
> **not executed there**. The pure-Python analytics and cycle maths *were* executed (16 tests pass).
> Please run the steps in section 10 and send me any error text; fixes are usually one line.

## 10. How to run (do this in order)
```
pip install django pillow
copy db.sqlite3 db.sqlite3.backup           # keep your data safe before migrating
python manage.py makemigrations --check --dry-run   # should say "No changes detected"
python manage.py migrate                    # applies 0007 (new columns/tables) and 0008 (6 default categories)
python manage.py test                       # whole suite
python manage.py seed_demo                  # optional demo data (Meera has cycle tracking on; test_spam shows flagged data)
python manage.py runserver
```
If `makemigrations --check` reports changes, run `python manage.py makemigrations` and keep the new file (my hand-written
migration differed from Django's output in some tiny detail; no data is affected).
Demo logins: `demo_admin / Admin@12345`; `aarav`, `meera`, `sam` / `User@12345`.

## 2. Files changed / added and why
| File | What changed |
|---|---|
| `tracker/models.py` | `UserProfile` + height, weight, fitness goal, activity level, cycle preference/averages, `onboarding_completed`; `HealthRecord.weight_kg`; new `MenstrualCycle`, `MenstrualSymptom`, `TrackerCategory`, `Announcement`, `AdminAuditLog`. `approval_status` is kept but unused (no data dropped). |
| `tracker/migrations/0007…`, `0008…` | Additive schema changes; seeds Fitness, Nutrition, Hydration, Sleep, Weight, Menstrual Tracking. |
| `tracker/analytics.py` (new) | Pure functions: weekly/monthly report, trend comparison, consistency score, goal completion, rule-based insights. |
| `tracker/cycle.py` (new) | Pure functions: cycle length, next-period estimate, calendar grid. |
| `tracker/stats.py` | `series()` now carries weight/meal/workout counts; `health_overview()`, cycle summary, admin statistics. |
| `tracker/forms.py` | Onboarding + profile fields, weight in daily log, cycle/symptom forms, category/announcement/admin-profile forms. |
| `tracker/views.py` | Onboarding, reports, cycle pages, new dashboard; approval resets removed. |
| `tracker/admin_views.py` | Rewritten: overview, users, records, categories, announcements, settings. `review_record` removed. |
| `tracker/urls.py`, `admin.py`, `seed_demo.py`, `tests.py` | New routes; admin registrations; demo data; ~110 tests. |
| Templates | New: `onboarding`, `reports`, `cycle`, `admin_base` (sidebar), `admin_users`, `admin_records`, `admin_categories`, `admin_announcements`, `admin_settings`, `admin_form`, `confirm_delete`, `_field`, `_pager`. Rewritten: `user_dashboard`, `admin_dashboard`, `admin_user_detail`. Edited: `base`, `profile`, `tracker`, `save`, `update`. |
| `static/tracker/style.css` | Appended styles (gauge, insights, calendar, admin shell). Existing design tokens reused. |

## 3. Database design decisions
* `UserProfile` is reused instead of a new `UserHealthProfile` model.
* Cycle length is **derived** from consecutive period start dates, never stored twice.
* `TrackerCategory` has **no foreign key** from any record table, so deleting a category cannot delete user data.
  Built-in categories can only be deactivated. Deactivating *Menstrual Tracking* hides the cycle feature site-wide.
* No `HealthReport` table: reports are computed live from real records (nothing to go stale).

## 4. Onboarding (Part 1)
`/onboarding/` (signup redirects here; existing users see a banner until they finish or skip). Gender options are
Male / Female / Non-binary / Prefer not to say. Cycle tracking is an **opt-in checkbox for everyone**; choosing "Female"
only shows a hint. Everything is editable later on `/profile/`. **Test:** sign up → complete form → dashboard banner disappears;
tick/untick cycle tracking in My profile and watch the "Cycle" nav link appear/disappear.

## 5. Analysis, trends, consistency, insights (Part 2 + your 3 extras)
* **Averages:** steps/sleep/water over days that have a daily log; calories eaten over days with a meal; calories burned over *all*
  days (rest days = 0); workouts per week = workout days ÷ days × 7.
* **Trend:** current period vs the previous equal period; change under ±5 % = "stable"; for calories eaten "improved" means closer to your calorie goal.
* **Goal completion %:** daily goal checks fully met ÷ all checks (4 goals × days).
* **Consistency Score:** per day per goal `min(actual ÷ goal, 1)` (unlogged day = 0) → average per goal → average of the 4 goals ×100.
  Shown with its explanation on the dashboard and report. It is explicitly *not* a medically validated score.
* **Insights:** ordered rules in `analytics.generate_insights`, each showing the numbers behind it; no diagnoses.
  Includes a sleep-vs-mood pattern from the user's own data, a natural bridge to the ML stage.
* **Later ML ideas:** predict next-day mood from sleep/steps/water (regression), cluster weekly profiles (k-means),
  flag unusual weeks (anomaly detection). Describe the seeded data as synthetic in your write-up.
**Test:** `/reports/` weekly and monthly; log two weeks of data and compare.

## 6. User dashboard (Part 3)
Announcements, today's overview, daily goals, weekly summary strip, consistency gauge, sleep and steps charts, nutrition donut,
workout summary, weight progress, personalised suggestions, cycle widget (only if enabled), recent logs.

## 7–8. Admin area (Part 4)
Sidebar pages: Overview · Users · Health records · Categories · Announcements · Settings & security.
* Approve/Reject removed everywhere.
* **Privacy:** values hidden until "Reveal" (POST) and every reveal/deletion goes to `AdminAuditLog`; menstrual data is never visible to admins;
  only entries flagged invalid (empty, implausible, no owner, test/spam account) can be deleted from the records page.
* Deleting a user/category/record/announcement uses a GET confirmation page, then a POST.
* "Active" = accounts that can log in; "Blocked" = `is_active=False` (the existing mechanism).

## 9. Tests
`python manage.py test` includes: analytics maths by hand, cycle estimates, onboarding rules, cycle validation and privacy between users,
report numbers from real records, admin permissions (users get 403, anonymous get redirected), privacy reveal/audit, category safety,
announcement lifecycle, password change, and a check that models and migrations agree.
