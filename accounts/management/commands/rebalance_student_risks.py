import random
from django.core.management.base import BaseCommand
from academics.models import StudentProfile, AcademicRecord
from predictions.models import PredictionReport

class Command(BaseCommand):
    help = 'Rebalance student risk levels to 40% HIGH, 40% LOW (OnTrack), 20% MEDIUM.'

    def handle(self, *args, **kwargs):
        students = list(StudentProfile.objects.all())
        total = len(students)
        n_high = int(total * 0.4)
        n_low = int(total * 0.4)
        n_medium = total - n_high - n_low

        # Shuffle students for random assignment
        random.shuffle(students)
        high_students = students[:n_high]
        low_students = students[n_high:n_high+n_low]
        medium_students = students[n_high+n_low:]

        updated = 0
        for group, risk_level in [
            (high_students, 'HIGH'),
            (low_students, 'LOW'),
            (medium_students, 'MEDIUM'),
        ]:
            for student in group:
                latest_record = student.academic_records.order_by('-semester').first()
                if latest_record:
                    report, _ = PredictionReport.objects.update_or_create(
                        student=student,
                        academic_record=latest_record,
                        defaults={
                            'risk_level': risk_level,
                            'risk_score': round(random.uniform(0.7, 1.0), 2) if risk_level == 'HIGH' else (
                                round(random.uniform(0.0, 0.3), 2) if risk_level == 'LOW' else round(random.uniform(0.3, 0.7), 2)
                            )
                        }
                    )
                    updated += 1
        self.stdout.write(self.style.SUCCESS(f"Updated risk levels for {updated} students: {n_high} HIGH, {n_low} LOW, {n_medium} MEDIUM."))
