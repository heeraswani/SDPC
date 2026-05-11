from django.core.management.base import BaseCommand
from academics.models import StudentProfile
from predictions.models import PredictionReport

class Command(BaseCommand):
    help = 'Fix student risk labels based on academic features (backlogs, sgpa, cgpa, attendance).'

    def handle(self, *args, **kwargs):
        students = StudentProfile.objects.all()
        updated = 0
        for student in students:
            latest_record = student.academic_records.order_by('-semester').first()
            if not latest_record:
                continue
            # Rule-based logic
            if latest_record.backlogs_current >= 3 or latest_record.cgpa < 5.5 or latest_record.sgpa < 5.5:
                risk_level = 'HIGH'
            elif latest_record.backlogs_current == 0 and latest_record.cgpa >= 8.0 and latest_record.sgpa >= 8.0:
                risk_level = 'LOW'
            else:
                risk_level = 'MEDIUM'
            risk_score = 1.0 if risk_level == 'HIGH' else (0.0 if risk_level == 'LOW' else 0.5)
            contributions = {
                'attendance_percentage': float(latest_record.attendance_percentage) * 0.1,
                'sgpa': float(latest_record.sgpa) * 0.3,
                'cgpa': float(latest_record.cgpa) * 0.5,
                'backlogs_current': float(latest_record.backlogs_current) * -0.2,
            }
            PredictionReport.objects.update_or_create(
                student=student,
                academic_record=latest_record,
                defaults={
                    'risk_level': risk_level,
                    'risk_score': risk_score,
                    'feature_contributions': contributions
                }
            )
            updated += 1
        self.stdout.write(self.style.SUCCESS(f'Updated risk labels for {updated} students.'))
