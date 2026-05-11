from django.core.management.base import BaseCommand
from django.db import transaction


class Command(BaseCommand):
    help = 'Rebuild StudentProfile.enrollment_number as "DepartmentName_semnumber_00".'

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show changes without writing to the database.",
        )

    def handle(self, *args, **options):
        dry_run = bool(options["dry_run"])

        from academics.models import StudentProfile

        qs = StudentProfile.objects.all().prefetch_related("academic_records")
        total = qs.count()
        changes = []

        for sp in qs.iterator():
            new_val = sp.rebuild_enrollment_number(save=False)
            if sp.enrollment_number != new_val:
                changes.append((sp.id, sp.enrollment_number, new_val))

        self.stdout.write(f"Students: {total}")
        self.stdout.write(f"Will update: {len(changes)}")

        if dry_run:
            for pk, old, new in changes[:50]:
                self.stdout.write(f"{pk}: {old} -> {new}")
            if len(changes) > 50:
                self.stdout.write("... (truncated)")
            return

        if not changes:
            self.stdout.write("Nothing to update.")
            return

        with transaction.atomic():
            for pk, _, new in changes:
                StudentProfile.objects.filter(pk=pk).update(enrollment_number=new)

        self.stdout.write(self.style.SUCCESS(f"Updated {len(changes)} students."))

