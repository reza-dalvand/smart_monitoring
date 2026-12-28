from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

User = get_user_model()


class Command(BaseCommand):
    help = "ایجاد امن اولین حساب مدیر سیستم (بدون دسترسی Django Admin)"

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument("--first-name", required=True)
        parser.add_argument("--last-name", required=True)

    def handle(self, *args, **options):
        import getpass
        username = options["username"]
        if User.objects.filter(username=username).exists():
            raise CommandError("این نام کاربری قبلاً ثبت شده است.")
        p1 = getpass.getpass("رمز عبور: ")
        p2 = getpass.getpass("تکرار رمز عبور: ")
        if p1 != p2 or not p1:
            raise CommandError("رمزهای عبور یکسان نیستند.")
        user = User.objects.create_user(
            username=username, password=p1,
            first_name=options["first_name"], last_name=options["last_name"],
            role=User.Role.SYSTEM, is_staff=False, is_superuser=False,
        )
        self.stdout.write(self.style.SUCCESS(f"مدیر سیستم «{user.username}» ایجاد شد."))