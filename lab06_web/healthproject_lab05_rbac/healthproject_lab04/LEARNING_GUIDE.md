# Personal Health Tracker – Lab 06 Learning Guide
Cookies · Sessions · Authentication · Authorization · Database

## 0. How to run
```
pip install django pillow
python manage.py migrate          # applies the NEW migrations (your old data is kept)
python manage.py seed_demo        # OPTIONAL: demo accounts + 30 days of sample data
python manage.py runserver        # open http://127.0.0.1:8000/
python manage.py test             # 74 automated tests
```
Demo logins (only after `seed_demo`): admin `demo_admin` / `Admin@12345`; users `aarav`, `meera`, `sam` / `User@12345`.
Your own superusers (e.g. `dhrisya`) still work: log in with **Administrator** selected.

---
## 1. The four big ideas (simple language)

| Idea | One-line meaning | Where in this project |
|---|---|---|
| **Authentication** | "Who are you?" – proving identity with username + password | `user_login` in `views.py`; Django's `AuthenticationForm` checks the password hash |
| **Authorization** | "What are you allowed to do?" – permissions by role | `permissions.py` (`role_required`), Admin/User groups |
| **Session** | Data the **server** remembers about one visitor. The browser only holds a random key | `start_session`, `count_visit` in `views.py`; stored in table `django_session` |
| **Cookie** | A small piece of text the **browser** stores and sends with every request | `set_cookie` / `delete_cookie` in `views.py`; `Cookies` object in `app.js` |

**Cookie vs Session:** a cookie lives in the browser (user can see/edit it, so never put secrets there). A session lives on the server; the only cookie involved is `sessionid`, a long random key that points to the server-side row. Our refresh counter is in the session, so a user cannot cheat by editing a cookie.

**Login flow:** form POST → Django checks password → `login()` creates a session row + sends `sessionid` cookie → every later request carries the cookie → Django looks up the row → `request.user` is set.

---
## 2. What changed, file by file

### 2.1 Landing page (`urls.py`, `views.landing`, `templates/tracker/index.html`)
*Why:* `/` used to redirect straight to login. Now `''` → `landing` (public, no login). `home/` is the old "send me to my dashboard" view.
*How it works:* `landing` calls `stats.site_totals()` which runs `COUNT` queries (`Workout.objects.count()` etc.) so the numbers are real. The Login button links to `/login/`, so the login page only appears when clicked.
*Test:* open `/` while logged out → landing; click **Login** → login form.

### 2.2 Models and migrations (`models.py`, `migrations/0005`, `0006`)
*Why:* the app needed workouts, meals and goals, and duplicate/invalid data had to be blocked. Nothing was deleted – migrations only **add**.
- `UserProfile` + goal fields (`water_goal`, `sleep_goal`, `steps_goal`, `calorie_goal`, `active_minutes_goal`); age/gender now optional so a profile can be auto-created.
- `HealthRecord` (daily water/sleep/steps/mood) + `UniqueConstraint(user, date)` → **one record per user per day**, + validators (water 0-10 L, sleep 0-24 h, mood 1-5).
- New `Workout` (type, name, minutes, calories burned) and `Meal` (type, name, calories, carbs/protein/fat), each with a `ForeignKey` to `User` → **every row has an owner**.
- `0006` creates the `Admin` and `User` groups if missing.
*Concept:* a `ForeignKey(User)` is how the database links a record to its owner; `on_delete=CASCADE` deletes a user's records with the user.

### 2.3 Authorization (`permissions.py`)
```python
def get_role(user): ...          # 'admin' (superuser or Admin group), 'user' (User group) or None
def role_required(role):         # decorator
    # not logged in -> redirect to login   (authentication)
    # wrong role    -> 403 page            (authorization)
```
Each view is decorated, e.g. `@admin_required def admin_dashboard(...)`. A user opening `/admin-dashboard/` gets **403**, and an admin opening `/tracker/` also gets 403 (roles are separate).
**Data isolation** is a second layer: every query is filtered `filter(user=request.user)` and single-record views use `get_object_or_404(HealthRecord, id=id, user=request.user)`, so another person's id gives **404**.

### 2.4 Login, Remember Me, role choice (`views.user_login`, `forms.RoleLoginForm`)
The form has *Log in as: User / Administrator*, username, password, *Remember me*. After the password check we compare the chosen role with `get_role(user)`; mismatch → error, no session.

### 2.5 Sessions (`views.start_session`, `count_visit`, `settings.py`)
```python
login(request, user)
s = request.session
s['user_id'] = user.pk;  s['username'] = user.username;  s['role'] = get_role(user)
s['login_time'] = ...;   s['visit_count'] = 0
s.set_expiry(7 days if remember else 0)     # 0 = until the browser closes
```
`count_visit` does `request.session['visit_count'] = request.session.get('visit_count', 0) + 1` and is called inside `user_dashboard` and `admin_dashboard`. Each refresh/revisit +1; the template prints *"You have visited this website N times during your current session."*
- Stays active across pages/refresh because the `sessionid` cookie is re-sent each time.
- **Logout** (`user_logout`, POST only) calls `logout(request)` → `session.flush()` → the row in `django_session` is deleted and the cookie cleared. Logging in again restarts the counter at 0.
- Settings: `SESSION_COOKIE_HTTPONLY=True` (JavaScript can't read it), `SESSION_COOKIE_SAMESITE='Lax'`, `SESSION_COOKIE_AGE` 7 days.
- Admin dashboard also decodes `django_session` (`stats.active_session_user_ids`) to show who is **online**.

### 2.6 Cookies (`views.py`, `app.js`, `templates/tracker/cookies.html`)
| Cookie | Set by | Lifetime | Purpose |
|---|---|---|---|
| `sessionid` | Django | session / 7 days | server-side session key (HttpOnly) |
| `csrftoken` | Django | 1 year | form protection |
| `remembered_username` | server, only if Remember me | 30 days, HttpOnly | pre-fills username (**never the password**) |
| `theme` | JavaScript toggle or Cookie page | 1 year | light/dark; server reads it to draw the right colours |
| `last_login_at` | server at login | 30 days | "last login on this browser" |

**CRUD demo (`/cookies/`)**: *Read* – `request.COOKIES` (server) and `document.cookie` (JS; note `sessionid` is missing – HttpOnly). *Create/Update* – `response.set_cookie(name, value, max_age=...)` (same call; same name overwrites). *Delete* – `response.delete_cookie(name)` (sends it already expired). *Clear* – "Clear all preference cookies" (does not touch the login session).
Login without Remember me **deletes** `remembered_username`. Only whitelisted names (`theme`, `remembered_username`, `last_login_at`, `demo_*`) can be changed – you can't forge `sessionid` from this page.

### 2.7 Health features (`forms.py`, `views.py`, `stats.py`)
- **Forms** (`HealthRecordForm`, `WorkoutForm`, `MealForm`) replace the raw `request.POST.get(...)`, so bad values (water 50 L, negative steps, future dates) are rejected with messages. `OwnedModelForm` sets `user` itself, so nobody can submit someone else's id.
- **Daily log** `/tracker/`, history `/save/`, edit `/update/<id>/`, delete `/delete/<id>/` (POST only). Editing resets approval to *Pending* (original rule kept).
- **Workouts** `/workouts/`, **Meals** `/meals/`: add, edit, delete.
- **Water**: one-tap +250/500/750 ml on the dashboard (`add_water`) adds to today's record; remaining water = goal − drunk.
- **Progress** `/progress/?range=daily|weekly|monthly`: averages, days goal was hit, Chart.js charts (shipped locally in `static/tracker/vendor`, works offline).
- **Goals** are edited on `/profile/`.
- `stats.py` holds all the arithmetic so views stay short.

### 2.8 Admin (`admin_views.py`)
Dashboard: totals (users, activities, meals, water, sleep, pending), 14-day activity chart, searchable user table (online/active/deactivated, last login), recent-activity feed, record approvals (filter by status). **View** opens one user's dashboard (read-only + approve/reject). **Deactivate** (user can't log in) and **Delete** (cascade) are POST-only with a confirm box and work only on normal users, never on admins.

### 2.9 Design (`static/tracker/style.css`, `base.html`, `app.js`)
One `base.html` (navbar, messages, footer) that every page extends = consistent look. CSS variables define the palette; the dark theme just swaps them. Responsive grid + mobile menu.

---
## 3. How to test by hand
1. Logged out, open `/` → landing page; click **Login** → login page.
2. Log in as *User* → user dashboard. Refresh 3 times → counter 1, 2, 3, 4.
3. Browser DevTools → Application → Cookies: see `sessionid` (HttpOnly ✔).
4. Open `/admin-dashboard/` as the user → 403. Log out → counter/session gone; `/user-dashboard/` redirects to login.
5. Tick **Remember me**, log in, log out → login page pre-fills your username (cookie, 30 days).
6. Click the sun icon → theme changes, persists after refresh; see `theme` in `/cookies/`.
7. Log in as *Administrator* → admin dashboard; View a user; Approve a record; Deactivate a user, then try logging in as them.
8. Two different browsers (or one private window) as two users: each sees only their own data; try `/update/<other user's id>/` → 404.
9. Shrink the browser window / use device mode → mobile layout.
10. `python manage.py test` → all tests pass.

## 4. Security notes
Passwords are hashed by Django and never stored in cookies; forms use `{% csrf_token %}`; logout/delete/review are POST-only; `next` redirects are checked with `url_has_allowed_host_and_scheme`. Before real deployment: set `DEBUG=False`, a secret `SECRET_KEY`, `ALLOWED_HOSTS`, and `SESSION_COOKIE_SECURE=True` with HTTPS.

## 5. Things I preserved / decided
Existing users, profiles and the 6 health records are kept (5 old records without an owner still appear for the admin as "Unassigned legacy record"). Timezone changed to `Asia/Kolkata` so "today" matches your date. The old password-reset pages and Django admin (`/admin/`) still work.
