import secrets
from datetime import datetime, timedelta, timezone

import jwt
from django.conf import settings


def generate_otp():
    return f'{secrets.randbelow(10 ** 6):06d}'


def generate_jwt(doctor, remember=False):
    now = datetime.now(timezone.utc)
    lifetime = timedelta(days=settings.REMEMBER_DAYS) if remember else timedelta(hours=settings.SESSION_HOURS)
    payload = {
        'doctor_id': doctor.doctor_id,
        'role': doctor.role,  # only used by the frontend to choose menus
        'exp': now + lifetime,
        'iat': now,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm='HS256')
