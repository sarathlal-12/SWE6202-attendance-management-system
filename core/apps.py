from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Shared, site-wide pieces: template helpers for the layout and partials (SCRUM-81)."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'core'
