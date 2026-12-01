# Personal Health Tracker (`HealthTracker`)

A Django-based personal health, nutrition, and fitness tracking web application featuring role-based access control (User & Admin), automated multi-item meal and calorie calculation backed by a 146-item food database, personalized nutrition tips, analytics and reports, optional menstrual cycle tracking, and profile image management.

---

## Key Features

### User Features

- **Authentication & Role-Based Login** (`/signup/`, `/login/`, `/logout/`, `/password-reset/`)
  - Users are assigned to the `User` group on signup; administrators belong to the `Admin` group (or `is_superuser=True`).
  - Login validates credentials and selected role (`User` or `Administrator`).
  - Optional **Remember me** (7-day DB-backed session vs. expire-on-browser-close) and cookie preferences (`/cookies/`).

- **Onboarding & Profile Management** (`/onboarding/`, `/profile/`)
  - Collects name, age, gender, height, weight, fitness goal, activity level, and daily targets (water, sleep, steps, calories, active minutes), with opt-in cycle tracking.
  - Profile picture upload, preview, instant upload, and removal.
  - Server-side validation for `.jpg`, `.jpeg`, `.png`, and `.webp`, a 5 MB maximum file size, and image integrity validation using Pillow.

- **Daily Health Log & History** (`/tracker/`, `/save/`, `/water/add/`)
  - Logs daily water (L), sleep (h), steps, mood (1–5), and optional weight (kg).
  - Enforces one record per user per day.

- **Automated Food & Calorie Tracking** (`/meals/`, `/api/foods/search/`)
  - Food database containing **146 foods across 11 categories**, including Kerala and South Indian dishes, Indian curries and breads, grains, proteins, fruits, vegetables, dairy, nuts and seeds, snacks, beverages, and international foods.
  - Nutritional values stored per 100 g: calories, protein, carbohydrates, fat, and fiber.
  - Predictive food search with alternative-spelling normalization (e.g., `chapathi`/`chapati`, `biriyani`/`biryani`, `porotta`/`parotta`, `idly`/`idli`, `dosai`/`dosa`).
  - Log multiple food items per meal (Breakfast, Lunch, Dinner, or Snack).
  - Dynamic client-side preview and server-side nutrition calculations based on gram quantities.

- **Workouts & Progress** (`/workouts/`, `/progress/`)
  - Log activities such as walking, running, cycling, gym, yoga, swimming, sports, and other activities.
  - Track workout duration and calories burned, and visualize trends.

- **Analytics, Consistency Score & Reports** (`/user-dashboard/`, `/reports/`)
  - Interactive dashboard charts using Chart.js.
  - Weekly and monthly reports, period comparisons, goal completion percentages, a 0–100 Consistency Score, and rule-based insights.

- **Tips Corner – Nutrition & Healthy Eating** (`/tips/`)
  - Educational spotlights for protein, fiber, iron, and calcium.
  - Balanced plate guidance, meal ideas, and hydration advice.
  - Personalized, non-judgmental suggestions based on recent 7-day meal and hydration logs, with general guidance when data is limited.

- **Optional Menstrual Cycle Tracking** (`/cycle/`)
  - Opt-in tracking of period start/end dates and daily symptoms.
  - Cycle lengths and next-period estimates are derived from logged start dates.
  - Menstrual tracking data is not visible to administrators.

### Administrator Features

- **Overview & User Management** (`/manage/users/`, `/manage/users/<user_id>/`)
  - Search and filter accounts, view profile avatars and record counts, block or activate accounts, and delete users with confirmation.

- **Privacy-Protected Record Inspection** (`/manage/records/`)
  - Health values remain hidden until an administrator clicks **Reveal**; this action is recorded in `AdminAuditLog`.
  - Menstrual data is never exposed to administrators.
  - Only flagged invalid or spam entries can be removed.

- **Categories & Announcements** (`/manage/categories/`, `/manage/announcements/`)
  - Manage tracker categories and deactivate system categories without deleting user records.
  - Broadcast site-wide announcements.

- **Admin Settings** (`/manage/settings/`)
  - View administrator accounts and update profiles.
  - Prevent genuine email collisions using a case-insensitive check.

---

## Tech Stack

- **Backend:** Python 3, Django (tested with Django 6.1.2)
- **Database:** SQLite (`db.sqlite3`)
- **Image Processing:** Pillow (`PIL`)
- **Frontend:** Django Templates, Vanilla JavaScript, CSS custom properties (light and dark themes)
- **Data Visualization:** Chart.js (vendored locally)
- **Version Control:** Git and GitHub

---

## Project Structure

```text
healthproject_lab04/
├── manage.py
├── db.sqlite3
├── ENHANCEMENT_GUIDE.md
├── LEARNING_GUIDE.md
├── README.md
├── media/
│   └── profile_pictures/          # Uploaded user avatars
├── healthproject_lab04/
│   ├── settings.py                # Django settings
│   ├── urls.py                    # Root URLconf and development media serving
│   ├── asgi.py
│   └── wsgi.py
└── tracker/
    ├── models.py                  # Application data models
    ├── forms.py                   # Forms and validation
    ├── views.py                   # User views and food search API
    ├── admin_views.py              # RBAC-protected admin views
    ├── urls.py                    # App URL routes
    ├── permissions.py              # Role and permission helpers
    ├── food_data.py                # 146 standardized foods
    ├── food_search.py              # Food search and nutrition calculations
    ├── nutrition_tips.py            # Nutrition tips and personalized analysis
    ├── analytics.py                 # Reports, trends, score, and insights
    ├── cycle.py                     # Cycle calculations and calendar helpers
    ├── stats.py                     # Dashboard/admin aggregations
    ├── context_processors.py         # Shared context
    ├── admin.py                     # Django admin registrations
    ├── tests.py                     # Automated test suite (132 tests)
    ├── management/commands/
    │   ├── seed_foods.py             # Seeds food catalog
    │   └── seed_demo.py              # Creates demo accounts and sample data
    ├── migrations/                   # Database migrations and seed migrations
    ├── static/tracker/               # CSS, JavaScript, fonts, Chart.js
    └── templates/tracker/             # Application templates
