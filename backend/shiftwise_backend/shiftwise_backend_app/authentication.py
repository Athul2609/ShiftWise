import jwt
from django.conf import settings
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission

from .models import Doctor


class JWTAuthentication(BaseAuthentication):
    """
    Reads `Authorization: Bearer <token>`. The role is always taken from the
    database, so changing a role or deactivating a doctor applies immediately.
    """

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != b'bearer':
            return None
        if len(parts) != 2:
            raise AuthenticationFailed('Invalid token')
        try:
            payload = jwt.decode(parts[1], settings.SECRET_KEY, algorithms=['HS256'], options={'require': ['exp']})
        except jwt.ExpiredSignatureError:
            raise AuthenticationFailed('Your session has expired. Please sign in again.')
        except jwt.InvalidTokenError:
            raise AuthenticationFailed('Invalid token')

        doctor = Doctor.objects.filter(pk=payload.get('doctor_id'), is_active=True).first()
        if doctor is None:
            raise AuthenticationFailed('Account not found')
        return doctor, None

    def authenticate_header(self, request):
        return 'Bearer'


class IsManager(BasePermission):
    message = 'Only team managers can do this.'

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.is_manager


class IsAdmin(BasePermission):
    message = 'Only admins can do this.'

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.is_admin
