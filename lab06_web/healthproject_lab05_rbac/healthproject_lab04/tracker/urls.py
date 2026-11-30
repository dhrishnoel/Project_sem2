from django.contrib.auth import views as auth_views
from django.urls import path

from . import admin_views, views

urlpatterns = [
    # ---- public ----
    path('', views.landing, name='landing'),
    path('home/', views.home, name='home'),              # redirects by role
    path('signup/', views.signup, name='signup'),
    path('login/', views.user_login, name='login'),
    path('logout/', views.user_logout, name='logout'),
    path('cookies/', views.cookie_center, name='cookies'),

    # ---- password reset (unchanged) ----
    path('password-reset/', auth_views.PasswordResetView.as_view(
        template_name='tracker/password_reset.html'), name='password_reset'),
    path('password-reset/done/', auth_views.PasswordResetDoneView.as_view(
        template_name='tracker/password_reset_done.html'), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='tracker/password_reset_confirm.html'), name='password_reset_confirm'),
    path('reset/done/', auth_views.PasswordResetCompleteView.as_view(
        template_name='tracker/password_reset_complete.html'), name='password_reset_complete'),

    # ---- user area ----
    path('user-dashboard/', views.user_dashboard, name='user_dashboard'),
    path('profile/', views.profile, name='profile'),
    path('water/add/', views.add_water, name='add_water'),
    path('tracker/', views.tracker_page, name='tracker'),
    path('save/', views.save_page, name='save'),
    path('tips/', views.tips, name='tips'),
    path('update/<int:id>/', views.update_record, name='update'),
    path('delete/<int:id>/', views.delete_record, name='delete'),
    path('workouts/', views.workouts, name='workouts'),
    path('workouts/<int:id>/edit/', views.workouts, name='edit_workout'),
    path('workouts/<int:id>/delete/', views.delete_workout, name='delete_workout'),
    path('meals/', views.meals, name='meals'),
    path('meals/<int:id>/edit/', views.meals, name='edit_meal'),
    path('meals/<int:id>/delete/', views.delete_meal, name='delete_meal'),
    path('api/foods/search/', views.food_search_api, name='food_search_api'),
    path('progress/', views.progress, name='progress'),

    # ---- new user features ----
    path('onboarding/', views.onboarding, name='onboarding'),
    path('reports/', views.reports, name='reports'),
    path('cycle/', views.cycle_page, name='cycle'),
    path('cycle/toggle/', views.cycle_toggle, name='cycle_toggle'),
    path('cycle/<int:id>/delete/', views.cycle_delete, name='cycle_delete'),
    path('cycle/symptom/<int:id>/delete/', views.symptom_delete, name='symptom_delete'),

    # ---- admin area ----
    path('admin-dashboard/', admin_views.admin_dashboard, name='admin_dashboard'),
    path('manage/users/', admin_views.admin_users, name='admin_users'),
    path('manage/users/<int:user_id>/', admin_views.admin_user_detail, name='admin_user_detail'),
    path('manage/users/<int:user_id>/toggle/', admin_views.toggle_user, name='toggle_user'),
    path('manage/users/<int:user_id>/delete/', admin_views.delete_user, name='delete_user'),
    path('manage/records/', admin_views.admin_records, name='admin_records'),
    path('manage/records/<str:kind>/<int:id>/delete/', admin_views.delete_record, name='delete_record'),
    path('manage/categories/', admin_views.admin_categories, name='admin_categories'),
    path('manage/categories/<int:id>/edit/', admin_views.edit_category, name='edit_category'),
    path('manage/categories/<int:id>/toggle/', admin_views.toggle_category, name='toggle_category'),
    path('manage/categories/<int:id>/delete/', admin_views.delete_category, name='delete_category'),
    path('manage/announcements/', admin_views.admin_announcements, name='admin_announcements'),
    path('manage/announcements/<int:id>/edit/', admin_views.edit_announcement, name='edit_announcement'),
    path('manage/announcements/<int:id>/toggle/', admin_views.toggle_announcement, name='toggle_announcement'),
    path('manage/announcements/<int:id>/delete/', admin_views.delete_announcement, name='delete_announcement'),
    path('manage/settings/', admin_views.admin_settings, name='admin_settings'),
]
