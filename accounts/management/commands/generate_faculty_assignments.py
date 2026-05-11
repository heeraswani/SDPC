from django.core.management.base import BaseCommand
from academics.models import FacultyProfile, FacultyAssignment, BRANCH_CHOICES

class Command(BaseCommand):
    help = 'Assign one faculty per branch per semester (6 semesters x 5 branches = 30 assignments)'

    def handle(self, *args, **kwargs):
        FacultyAssignment.objects.all().delete()
        faculties = {f.branch: f for f in FacultyProfile.objects.all()}
        branches = [b[0] for b in BRANCH_CHOICES]
        for branch in branches:
            faculty = faculties.get(branch)
            if not faculty:
                self.stdout.write(self.style.ERROR(f'No faculty found for branch {branch}'))
                continue
            for semester in range(1, 7):
                FacultyAssignment.objects.create(faculty=faculty, branch=branch, semester=semester)
                self.stdout.write(self.style.SUCCESS(f'Assigned {faculty.user.get_full_name()} to {branch} Sem {semester}'))
        self.stdout.write(self.style.SUCCESS('All faculty assignments created!'))
