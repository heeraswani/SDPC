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

RISK_LEVELS = (
    ("LOW", 0.45),
    ("HIGH", 0.45),
    ("MEDIUM", 0.10),
)

class Command(BaseCommand):
    help = 'Generate 800 students with specified risk distribution.'

    def handle(self, *args, **kwargs):
        total = 800
        risk_counts = {
            'LOW': int(total * 0.45),
            'HIGH': int(total * 0.45),
            'MEDIUM': total - int(total * 0.45) * 2
        }
        risk_pool = (['LOW'] * risk_counts['LOW'] +
                     ['HIGH'] * risk_counts['HIGH'] +
                     ['MEDIUM'] * risk_counts['MEDIUM'])
        random.shuffle(risk_pool)
        branches = [b[0] for b in BRANCH_CHOICES]
        for i in range(total):
            first = random.choice(STUDENT_FIRST_NAMES)
            last = random.choice(STUDENT_LAST_NAMES)
            username = f"student_extra_{i+1}"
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
                enrollment_number = f"ENR_EXTRA{1000+i+1}"
                batch_year = random.choice([2022, 2023, 2024])
                student_profile = StudentProfile.objects.create(
                    user=user,
                    enrollment_number=enrollment_number,
                    branch=branch,
                    batch_year=batch_year
                )
                # Assign 1-4 academic records (semesters)
                num_sems = random.randint(1, 4)
                for sem in range(1, num_sems+1):
                    record = AcademicRecord.objects.create(
                        student=student_profile,
                        semester=sem,
                        attendance_percentage=random.uniform(60, 100),
                        sgpa=round(random.uniform(5.0, 10.0), 2),
                        cgpa=round(random.uniform(5.0, 10.0), 2),
                        backlogs_current=random.randint(0, 3),
                        fee_dues=random.choice([True, False])
                    )
                    # Assign risk level to the first academic record only
                    if sem == 1 and risk_pool:
                        risk_level = risk_pool.pop()
                        PredictionReport.objects.create(
                            student=student_profile,
                            academic_record=record,
                            risk_level=risk_level,
                            risk_score=round(random.uniform(0.5, 1.0), 2) if risk_level != 'LOW' else round(random.uniform(0.0, 0.5), 2)
                        )
            self.stdout.write(self.style.SUCCESS(f"Created student: {first} {last} in {branch}"))
        self.stdout.write(self.style.SUCCESS("800 students with balanced risk levels generated!"))
