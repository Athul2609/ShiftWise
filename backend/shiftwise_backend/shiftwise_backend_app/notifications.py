import logging
import threading

from django.conf import settings
from django.core.mail import EmailMessage, get_connection
from django.db import transaction

from .models import Doctor, Notification

logger = logging.getLogger(__name__)


def notify(doctors, message, email=True):
    """Tell doctors something in the app and, once the transaction commits, by email."""
    doctors = [d for d in {d.pk: d for d in doctors}.values() if d.is_active]
    Notification.objects.bulk_create(Notification(doctor=d, message=message) for d in doctors)
    if email and settings.EMAIL_HOST and doctors:
        addresses = [d.email for d in doctors]
        transaction.on_commit(lambda: _deliver(addresses, message))


def notify_managers(message, email=False):
    notify(Doctor.objects.filter(role__in=(Doctor.MANAGER, Doctor.ADMIN)), message, email=email)


def _deliver(addresses, message):
    if settings.EMAIL_IN_BACKGROUND:  # so nobody waits on the mail server
        threading.Thread(target=_send, args=(addresses, message)).start()
    else:
        _send(addresses, message)


def _send(addresses, message):
    # A mail problem must not undo or block the change people are being told about
    try:
        get_connection().send_messages([
            EmailMessage('ShiftWise update', message, settings.DEFAULT_FROM_EMAIL, [address])
            for address in addresses
        ])
    except Exception:
        logger.exception('Could not send notification emails')
