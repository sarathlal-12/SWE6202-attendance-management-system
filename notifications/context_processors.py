def notifications(request):
    """The number of unread notifications, for the menu badge on every page."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {}
    return {"unread_notifications": user.notifications.filter(read=False).count()}
