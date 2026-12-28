import time

from django.core.management.base import BaseCommand
from django.db import OperationalError

from ai_grading import services


class Command(BaseCommand):
    help = "Worker پایدار تصحیح تشریحی (صف DB-backed)"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="پردازش صف موجود و خروج")
        parser.add_argument("--interval", type=float, default=5.0)

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS("AI worker started"))
        while True:
            try:
                if services.rate_limited():
                    time.sleep(options["interval"])
                    continue
                job = services.claim_next_job()
                if job is None:
                    if options["once"]:
                        break
                    time.sleep(options["interval"])
                    continue
                services.process_job(job)
            except OperationalError:
                time.sleep(options["interval"])       # انتظار برای migrate شدن DB