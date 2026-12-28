import time

from django.core.management.base import BaseCommand
from django.db import OperationalError

from face import services


class Command(BaseCommand):
    help = "Worker اختیاری مقایسهٔ چهره"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")
        parser.add_argument("--interval", type=float, default=10.0)

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS("face worker started"))
        while True:
            try:
                n = services.process_pending()
                if options["once"] and n == 0:
                    break
                if n == 0:
                    time.sleep(options["interval"])
            except OperationalError:
                time.sleep(options["interval"])