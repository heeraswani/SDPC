import random
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from academics.models import StudentProfile, AcademicRecord, BRANCH_CHOICES
from predictions.models import PredictionReport

User = get_user_model()

STUDENT_FIRST_NAMES = [
    "John", "Jane", "Alex", "Emily", "Chris", "Katie", "Mike", "Laura", "Tom", "Sophia",
    "Ryan", "Olivia", "James", "Emma", "Liam", "Ava", "Noah", "Mia", "Lucas", "Ella"
]
STUDENT_LAST_NAMES = [
    "Patel", "Shah", "Mehta", "Desai", "Rao", "Singh", "Kumar", "Gupta", "Joshi", "Kapoor"
]

class Command(BaseCommand):
    help = 'Generate 350 students with HighRisk status.'

    def handle(self, *args, **kwargs):
        total = 350
        branches = [b[0] for b in BRANCH_CHOICES]
        for i in range(total):
            first = random.choice(STUDENT_FIRST_NAMES)
            last = random.choice(STUDENT_LAST_NAMES)
            username = f"student_highrisk_{i+1}"
            branch = random.choice(branches)
            if not User.objects.filter(username=username).exists():
                user = User.objects.create_user(
                    username=username,
                    email=f"{username}@example.com",
                    password="password123",
                    first_name=first,
                    last_name=last,
                    role="STUDENT"
                )
                enrollment_number = f"ENR_HIGHRISK{1000+i+1}"
                batch_year = random.choice([2022, 2023, 2024])
                student_profile = StudentProfile.objects.create(
                    user=user,
                    enrollment_number=enrollment_number,
                    branch=branch,
                    batch_year=batch_year
                )
                num_sems = random.randint(1, 4)
                for sem in range(1, num_sems+1):
                    record = AcademicRecord.objects.create(
                        student=student_profile,
                        semester=sem,
                        attendance_percentage=random.uniform(60, 100),
                        sgpa=round(random.uniform(5.0, 10.0), 2),
                        cgpa=round(random.uniform(4.0, 5.0), 2),  # Lower CGPA for HighRisk
                        backlogs_current=random.randint(1, 5),
                        fee_dues=random.choice([True, False])
                    )
                    # Assign HighRisk to the first academic record only
                    if sem == 1:
                        PredictionReport.objects.create(
                            student=student_profile,
                            academic_record=record,
                            risk_level='HIGH',
                            risk_score=round(random.uniform(0.7, 1.0), 2)
                        )
            self.stdout.write(self.style.SUCCESS(f"Created HighRisk student: {first} {last} in {branch}"))
        self.stdout.write(self.style.SUCCESS("350 HighRisk students generated!"))
