import csv
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from academics.models import FacultyProfile, StudentProfile, FacultyAssignment

User = get_user_model()

class Command(BaseCommand):
    help = 'Export all faculty, counselor, and student usernames, emails, roles, branch, and default password.'

    def handle(self, *args, **kwargs):
        with open('user_credentials.csv', 'w', newline='') as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(['Username', 'Email', 'Role', 'Branch', 'Semester', 'Default Password'])

            # Faculty
            for faculty in FacultyProfile.objects.select_related('user'):
                assignments = FacultyAssignment.objects.filter(faculty=faculty)
                if assignments.exists():
                    for a in assignments:
                        writer.writerow([
                            faculty.user.username,
                            faculty.user.email,
                            'Faculty',
                            a.get_branch_display(),
                            a.semester,
                            'password123'
                        ])
                else:
                    writer.writerow([
                        faculty.user.username,
                        faculty.user.email,
                        'Faculty',
                        faculty.get_branch_display(),
                        '',
                        'password123'
                    ])

            # Counselors
            for counselor in User.objects.filter(role='COUNSELOR'):
                counselor_branch = getattr(counselor, 'branch', '')
                writer.writerow([
                    counselor.username,
                    counselor.email,
                    'Counselor',
                    counselor_branch,
                    '',
                    'password123'
                ])

            # Students
            for student in StudentProfile.objects.select_related('user'):
                writer.writerow([
                    student.user.username,
                    student.user.email,
                    'Student',
                    student.get_branch_display(),
                    '',
                    'password123'
                ])
        self.stdout.write(self.style.SUCCESS('user_credentials.csv generated!'))
