import random
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from academics.models import FacultyProfile, StudentProfile, AcademicRecord, BRANCH_CHOICES

User = get_user_model()

FACULTY_NAMES = [
    ("Alice Johnson", "CSE"),
    ("Bob Smith", "IT"),
    ("Carol Lee", "CHEM"),
    ("David Brown", "MECH"),
    ("Eva Green", "MECHATRONICS"),
]

STUDENT_FIRST_NAMES = [
    "John", "Jane", "Alex", "Emily", "Chris", "Katie", "Mike", "Laura", "Tom", "Sophia",
    "Ryan", "Olivia", "James", "Emma", "Liam", "Ava", "Noah", "Mia", "Lucas", "Ella"
]
STUDENT_LAST_NAMES = [
    "Patel", "Shah", "Mehta", "Desai", "Rao", "Singh", "Kumar", "Gupta", "Joshi", "Kapoor"
]

COUNSELOR_NAMES = [
    ("Maya Patel", "CSE"),
    ("Rohan Sharma", "IT"),
    ("Priya Nair", "CHEM"),
    ("Arun Gupta", "MECH"),
    ("Neha Desai", "MECHATRONICS"),
]

class Command(BaseCommand):
    help = 'Generate demo faculty and student data for all branches.'

    def handle(self, *args, **kwargs):
        # Create counselors
        for name, branch in COUNSELOR_NAMES:
            first, last = name.split()
            username = f"counselor_{branch.lower()}"
            if not User.objects.filter(username=username).exists():
                User.objects.create_user(
                    username=username,
                    email=f"{username}@example.com",
                    password="password123",
                    first_name=first,
                    last_name=last,
                    role="COUNSELOR",
                    branch=branch,
                )
                self.stdout.write(self.style.SUCCESS(f"Created counselor: {name} for {branch}"))
            else:
                self.stdout.write(f"Counselor for {branch} already exists.")

        # Create faculty
        for name, branch in FACULTY_NAMES:
            first, last = name.split()
            username = f"faculty_{branch.lower()}"
            if not User.objects.filter(username=username).exists():
                user = User.objects.create_user(
                    username=username,
                    email=f"{username}@example.com",
                    password="password123",
                    first_name=first,
                    last_name=last,
                    role="FACULTY",
                    branch=branch,
                )
                FacultyProfile.objects.create(user=user, branch=branch)
                self.stdout.write(self.style.SUCCESS(f"Created faculty: {name} for {branch}"))
            else:
                self.stdout.write(f"Faculty for {branch} already exists.")

        # Create students
        branches = [b[0] for b in BRANCH_CHOICES]
        for i in range(200):
            first = random.choice(STUDENT_FIRST_NAMES)
            last = random.choice(STUDENT_LAST_NAMES)
            username = f"student_{i+1}"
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
                enrollment_number = f"ENR{1000+i+1}"
                batch_year = random.choice([2022, 2023, 2024])
                student_profile = StudentProfile.objects.create(
                    user=user,
                    enrollment_number=enrollment_number,
                    branch=branch,
                    batch_year=batch_year
                )
                # Create 1-4 academic records (semesters) per student
                for sem in range(1, random.randint(2, 5)):
                    AcademicRecord.objects.create(
                        student=student_profile,
                        semester=sem,
                        attendance_percentage=random.uniform(60, 100),
                        sgpa=round(random.uniform(5.0, 10.0), 2),
                        cgpa=round(random.uniform(5.0, 10.0), 2),
                        backlogs_current=random.randint(0, 3),
                        fee_dues=random.choice([True, False])
                    )
            self.stdout.write(self.style.SUCCESS(f"Created student: {first} {last} in {branch}"))
        self.stdout.write(self.style.SUCCESS("Demo data generation complete!"))
