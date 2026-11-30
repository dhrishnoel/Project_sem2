"""Context processors add variables to EVERY template automatically."""
from .permissions import get_role


def site_context(request):
    theme = request.COOKIES.get('theme', 'light')          # reading a cookie
    if theme not in ('light', 'dark'):
        theme = 'light'
    user = getattr(request, 'user', None)
    return {
        'theme': theme,
        'role': get_role(user) if user and user.is_authenticated else None,
    }
