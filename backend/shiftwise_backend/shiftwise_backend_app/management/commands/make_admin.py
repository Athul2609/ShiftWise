from django.core.management.base import BaseCommand

from shiftwise_backend_app.models import Doctor


class Command(BaseCommand):
    help = 'Make someone an admin, creating their account if needed. Use this to set up the first admin.'

    def add_arguments(self, parser):
        parser.add_argument('email')
        parser.add_argument('--name', default='Admin', help='used when the account is new')

    def handle(self, email, name, **options):
        doctor = Doctor.objects.filter(email__iexact=email).first() or Doctor(email=email, name=name)
        doctor.role, doctor.is_active = Doctor.ADMIN, True
        doctor.save()
        self.stdout.write(self.style.SUCCESS(f'{doctor.name} is now an admin.'))
