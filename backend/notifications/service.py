from .models import Notification


def notify(user, title, body='', kind=Notification.Kind.SYSTEM, link='', telegram=True):
    if user is None or not getattr(user, 'is_active', False):
        return None
    return Notification.objects.create(user=user, title=title[:200], body=body, kind=kind, link=link[:200],
                                       send_telegram=telegram)
