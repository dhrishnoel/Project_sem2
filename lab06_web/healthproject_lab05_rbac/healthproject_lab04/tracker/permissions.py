"""Authentication (who are you?) and Authorization (what may you do?)."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

ADMIN = 'admin'
USER = 'user'


def get_role(user):
    """Return 'admin', 'user' or None for a logged-in Django user."""
    if not user.is_authenticated:
        return None
    if user.is_superuser or user.groups.filter(name='Admin').exists():
        return ADMIN
    if user.groups.filter(name='User').exists():
        return USER
    return None


def role_required(role):
    """Decorator: the visitor must be logged in AND have exactly this role.

    * not logged in      -> redirected to the login page (Authentication)
    * wrong role         -> 403 "Access denied" page          (Authorization)
    """
    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapper(request, *args, **kwargs):
            if get_role(request.user) != role:
                return render(request, 'tracker/access_denied.html', status=403)
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator


admin_required = role_required(ADMIN)
user_required = role_required(USER)
