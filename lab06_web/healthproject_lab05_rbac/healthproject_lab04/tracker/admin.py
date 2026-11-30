from django.contrib import admin

from .models import (AdminAuditLog, Announcement, FoodItem, HealthRecord, Meal, MealItem,
                     MenstrualCycle, MenstrualSymptom, TrackerCategory, UserProfile)


@admin.register(HealthRecord)
class HealthRecordAdmin(admin.ModelAdmin):
    list_display = ('user', 'date', 'water', 'sleep', 'steps', 'mood', 'weight_kg')
    list_filter = ('date',)
    search_fields = ('user__username', 'user__email')


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'full_name', 'age', 'gender', 'fitness_goal', 'track_menstrual_cycle')
    search_fields = ('user__username', 'full_name', 'user__email')
    list_filter = ('gender', 'fitness_goal', 'track_menstrual_cycle')


@admin.register(TrackerCategory)
class TrackerCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'is_active', 'is_system')


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ('title', 'level', 'is_active', 'created_at')


@admin.register(AdminAuditLog)
class AdminAuditLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'admin', 'action', 'detail')
    readonly_fields = ('admin', 'action', 'detail', 'created_at')


@admin.register(FoodItem)
class FoodItemAdmin(admin.ModelAdmin):
    list_display = (
        'name', 'category', 'calories_per_100g', 'protein_per_100g',
        'carbs_per_100g', 'fat_per_100g', 'fiber_per_100g', 'serving_label', 'is_processed',
    )
    list_filter = ('category', 'is_processed')
    search_fields = ('name', 'aliases', 'nutrient_tags')


class MealItemInline(admin.TabularInline):
    model = MealItem
    extra = 0
    readonly_fields = ('calories', 'carbs_g', 'protein_g', 'fat_g', 'fiber_g')


@admin.register(Meal)
class MealAdmin(admin.ModelAdmin):
    list_display = ('user', 'date', 'meal_type', 'name', 'calories', 'protein_g', 'carbs_g', 'fat_g', 'fiber_g')
    list_filter = ('meal_type', 'date')
    search_fields = ('user__username', 'name')
    inlines = [MealItemInline]


# Menstrual data is deliberately NOT registered here: it stays private to each user.
