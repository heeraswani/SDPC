from django.core.management.base import BaseCommand
from django.db import transaction


class Command(BaseCommand):
    help = "Infer StudentProfile.gender (M/F) from student first names."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show counts without writing to the database.",
        )
        parser.add_argument(
            "--overwrite",
            action="store_true",
            help="Overwrite existing gender values.",
        )

    def handle(self, *args, **options):
        dry_run = bool(options["dry_run"])
        overwrite = bool(options["overwrite"])

        try:
            import gender_guesser.detector as gender
        except Exception:
            raise SystemExit(
                "Missing dependency 'gender-guesser'. Install it with: pip install gender-guesser"
            )

        from academics.models import StudentProfile

        detector = gender.Detector(case_sensitive=False)

        qs = StudentProfile.objects.select_related("user").all()
        if not overwrite:
            qs = qs.filter(gender__isnull=True)

        total = qs.count()
        m = f = unknown = 0

        updates = []
        for sp in qs.iterator():
            first_name = (sp.user.first_name or "").strip()
            if not first_name:
                unknown += 1
                continue

            guess = detector.get_gender(first_name)
            # Possible outputs: male, female, mostly_male, mostly_female, andy, unknown
            if guess in ("male", "mostly_male"):
                val = "M"
                m += 1
            elif guess in ("female", "mostly_female"):
                val = "F"
                f += 1
            else:
                unknown += 1
                continue

            updates.append((sp.id, val))

        self.stdout.write(f"Candidates: {total}")
        self.stdout.write(f"Inferred: M={m}, F={f}, Unknown/Skipped={unknown}")

        if dry_run:
            self.stdout.write("Dry run: no changes written.")
            return

        if not updates:
            self.stdout.write("Nothing to update.")
            return

        with transaction.atomic():
            for pk, val in updates:
                StudentProfile.objects.filter(pk=pk).update(gender=val)

        self.stdout.write(self.style.SUCCESS(f"Updated {len(updates)} students."))

