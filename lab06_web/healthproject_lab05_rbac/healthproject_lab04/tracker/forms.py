from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.utils import timezone
from django.utils.text import slugify

from .models import (Announcement, HealthRecord, MenstrualCycle, MenstrualSymptom, Meal, TrackerCategory,
                     UserProfile, Workout)


class NoFutureDateMixin:
    """Reject dates in the future (you can't log tomorrow's steps today)."""

    def clean_date(self):
        d = self.cleaned_data['date']
        if d > timezone.localdate():
            raise forms.ValidationError('The date cannot be in the future.')
        return d


class OwnedModelForm(forms.ModelForm):
    """A ModelForm for models that belong to a user.

    `user` is NOT a form field (so nobody can submit someone else's id).
    We attach it to the instance BEFORE validation so Django's unique-together
    check (duplicate prevention) can see it.
    """

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._owner = user
        if user is not None:
            self.instance.user = user

    def _get_validation_exclusions(self):
        # Django skips unique checks that involve a field that is not on the form.
        # `user` is deliberately not on the form, so we put it back in the checks.
        exclude = super()._get_validation_exclusions()
        exclude.discard('user')
        return exclude


class SignupForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ['username', 'email', 'password1', 'password2']

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email


class RoleLoginForm(AuthenticationForm):
    """Login form + 'Remember me' checkbox + which role the person is logging in as."""
    ROLE_CHOICES = [('user', 'User'), ('admin', 'Administrator')]

    login_as = forms.ChoiceField(choices=ROLE_CHOICES, initial='user', widget=forms.RadioSelect)
    remember_me = forms.BooleanField(required=False, label='Remember me')


class UserProfileForm(forms.ModelForm):
    profile_picture = forms.ImageField(
        required=False,
        widget=forms.ClearableFileInput(attrs={'accept': 'image/*'})
    )

    HEALTH_FIELDS = ['height_cm', 'weight_kg', 'fitness_goal', 'activity_level',
                     'track_menstrual_cycle', 'avg_cycle_length', 'avg_period_length']

    class Meta:
        model = UserProfile
        fields = ['full_name', 'age', 'gender', 'height_cm', 'weight_kg', 'fitness_goal', 'activity_level',
                  'track_menstrual_cycle', 'avg_cycle_length', 'avg_period_length', 'profile_picture']
        widgets = {'weight_kg': forms.NumberInput(attrs={'step': '0.1'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The cycle lengths have model defaults: leaving a box empty must fall back to them.
        for name in ('avg_cycle_length', 'avg_period_length'):
            self.fields[name].required = False

    def clean_avg_cycle_length(self):
        return self.cleaned_data.get('avg_cycle_length') or 28

    def clean_avg_period_length(self):
        return self.cleaned_data.get('avg_period_length') or 5


class OnboardingForm(UserProfileForm):
    """First-time setup: name, age and gender are required (gender may be 'Prefer not to say')."""

    class Meta(UserProfileForm.Meta):
        fields = ['full_name', 'age', 'gender', 'height_cm', 'weight_kg', 'fitness_goal', 'activity_level',
                  'track_menstrual_cycle', 'avg_cycle_length', 'avg_period_length']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields.pop('profile_picture', None)         # the picture is added later from the profile page
        self.fields['age'].required = True
        self.fields['gender'].required = True
        self.fields['gender'].choices = [('', 'Select…')] + [c for c in UserProfile.Gender.choices]


class GoalsForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ['water_goal', 'sleep_goal', 'steps_goal', 'calorie_goal', 'active_minutes_goal']
        labels = {
            'water_goal': 'Water goal (litres / day)',
            'sleep_goal': 'Sleep goal (hours / night)',
            'steps_goal': 'Steps goal (per day)',
            'calorie_goal': 'Calorie goal (kcal / day)',
            'active_minutes_goal': 'Exercise goal (minutes / day)',
        }
        widgets = {'water_goal': forms.NumberInput(attrs={'step': '0.1'}),
                   'sleep_goal': forms.NumberInput(attrs={'step': '0.5'})}


class HealthRecordForm(NoFutureDateMixin, OwnedModelForm):
    class Meta:
        model = HealthRecord
        fields = ['date', 'water', 'sleep', 'steps', 'mood', 'weight_kg']
        labels = {'water': 'Water intake (litres)', 'sleep': 'Sleep (hours)', 'steps': 'Steps walked',
                  'weight_kg': 'Weight today (kg, optional)'}
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'water': forms.NumberInput(attrs={'step': '0.1', 'min': 0, 'max': 10}),
            'sleep': forms.NumberInput(attrs={'step': '0.5', 'min': 0, 'max': 24}),
            'steps': forms.NumberInput(attrs={'min': 0}),
            'weight_kg': forms.NumberInput(attrs={'step': '0.1', 'min': 20, 'max': 400}),
            'mood': forms.NumberInput(attrs={'type': 'range', 'min': 1, 'max': 5, 'step': 1}),
        }


class WorkoutForm(NoFutureDateMixin, OwnedModelForm):
    class Meta:
        model = Workout
        fields = ['date', 'activity_type', 'title', 'duration_minutes', 'calories_burned']
        labels = {'duration_minutes': 'Duration (minutes)', 'calories_burned': 'Calories burned (kcal)',
                  'title': 'Workout name', 'activity_type': 'Type'}
        widgets = {'date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}


class MealForm(NoFutureDateMixin, OwnedModelForm):
    class Meta:
        model = Meal
        fields = ['date', 'meal_type', 'name', 'calories', 'carbs_g', 'protein_g', 'fat_g']
        labels = {'name': 'What did you eat?', 'meal_type': 'Meal', 'calories': 'Calories (kcal)',
                  'carbs_g': 'Carbs (g)', 'protein_g': 'Protein (g)', 'fat_g': 'Fat (g)'}
        widgets = {'date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}


# ===========================================================================
#  Menstrual cycle forms
# ===========================================================================
class MenstrualCycleForm(OwnedModelForm):
    class Meta:
        model = MenstrualCycle
        fields = ['period_start', 'period_end', 'notes']
        labels = {'period_start': 'Period start date', 'period_end': 'Period end date (leave empty if ongoing)'}
        widgets = {'period_start': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
                   'period_end': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}

    def clean_period_start(self):
        d = self.cleaned_data['period_start']
        if d > timezone.localdate():
            raise forms.ValidationError('The start date cannot be in the future.')
        return d

    def clean_period_end(self):
        d = self.cleaned_data.get('period_end')
        if d and d > timezone.localdate():
            raise forms.ValidationError('The end date cannot be in the future.')
        return d


class MenstrualSymptomForm(NoFutureDateMixin, OwnedModelForm):
    class Meta:
        model = MenstrualSymptom
        fields = ['date', 'symptom', 'severity']
        widgets = {'date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}


# ===========================================================================
#  Administrator forms
# ===========================================================================
class CategoryForm(forms.ModelForm):
    class Meta:
        model = TrackerCategory
        fields = ['name', 'description', 'is_active']

    def clean_name(self):
        name = ' '.join(self.cleaned_data['name'].split())
        if not slugify(name):
            raise forms.ValidationError('Please use letters or numbers in the name.')
        clash = TrackerCategory.objects.filter(name__iexact=name).exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError('A category with this name already exists.')
        return name

    def save(self, commit=True):
        obj = super().save(commit=False)
        if not obj.pk:                                   # the slug is fixed when the category is created
            base, slug, n = slugify(obj.name), slugify(obj.name), 2
            while TrackerCategory.objects.filter(slug=slug).exists():
                slug, n = f'{base}-{n}', n + 1
            obj.slug = slug
        if commit:
            obj.save()
        return obj


class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ['title', 'message', 'level', 'is_active']
        widgets = {'message': forms.Textarea(attrs={'rows': 4, 'maxlength': 1000})}

    def clean_title(self):
        t = self.cleaned_data['title'].strip()
        if len(t) < 3:
            raise forms.ValidationError('The title must be at least 3 characters.')
        return t


class AdminProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._original_email = (
            (self.instance.email or '').strip().lower()
            if self.instance and self.instance.pk
            else ''
        )

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        if not email:
            return email
        # Allow the admin to update their profile while keeping the email already on
        # their own record (even if another legacy row in the DB holds the same email).
        if self.instance.pk and email == self._original_email:
            return email
        clash = User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).first()
        if clash is not None:
            if clash.is_superuser or clash.groups.filter(name='Admin').exists():
                raise forms.ValidationError(
                    f'Another account already uses this email (administrator account "{clash.username}").'
                )
            if not clash.is_active:
                raise forms.ValidationError(
                    f'Another account already uses this email (blocked user "{clash.username}").'
                )
            raise forms.ValidationError(
                f'Another account already uses this email (user "{clash.username}").'
            )
        return email
