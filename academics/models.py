# academics/models.py
from django.db import models
from django.conf import settings


BRANCH_CHOICES = [
    ("CSE", "Computer Science"),
    ("IT", "IT"),
    ("MECH", "Mechanical"),
    ("CHEM", "Chemical"),
    ("MECHATRONICS", "Mechatronics"),
]

def _branch_display_map():
    return {code: display for code, display in BRANCH_CHOICES}


def format_student_enrollment(branch_code: str, semester: int, numeric_suffix: int) -> str:
    """
    Build a student identifier like: DepartmentName_semnumber_00
    Example: ComputerScience_3_07
    """
    display = _branch_display_map().get(branch_code, str(branch_code or "Dept"))
    dept = "".join(str(display).split())  # remove spaces
    sem = int(semester or 0)
    suffix = f"{int(numeric_suffix):02d}"
    return f"{dept}_{sem}_{suffix}"

# Faculty assignment per branch and semester
class FacultyAssignment(models.Model):
    faculty = models.ForeignKey('FacultyProfile', on_delete=models.CASCADE)
    branch = models.CharField(max_length=20, choices=BRANCH_CHOICES)
    semester = models.IntegerField()

    class Meta:
        unique_together = ('branch', 'semester')

    def __str__(self):
        return f"{self.get_branch_display()} - Sem {self.semester}: {self.faculty.user.get_full_name()}"


BRANCH_CHOICES = [
    ("CSE", "Computer Science"),
    ("IT", "IT"),
    ("MECH", "Mechanical"),
    ("CHEM", "Chemical"),
    ("MECHATRONICS", "Mechatronics"),
]

class StudentProfile(models.Model):
    GENDER_CHOICES = [
        ("M", "Male"),
        ("F", "Female"),
    ]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, limit_choices_to={'role': 'STUDENT'})
    enrollment_number = models.CharField(max_length=20, unique=True)
    branch = models.CharField(max_length=20, choices=BRANCH_CHOICES)
    batch_year = models.IntegerField(help_text="Year of admission, e.g., 2023")
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES, null=True, blank=True)

    def __str__(self):
        return f"{self.user.first_name} {self.user.last_name} - {self.enrollment_number}"

    @property
    def latest_semester(self) -> int:
        rec = self.academic_records.order_by("-semester").first()
        return int(rec.semester) if rec else 1

    def rebuild_enrollment_number(self, *, save: bool = False) -> str:
        new_val = format_student_enrollment(self.branch, self.latest_semester, self.id or 0)
        if save:
            self.enrollment_number = new_val
            self.save(update_fields=["enrollment_number"])
        return new_val

    @property
    def department(self):
        return self.get_branch_display()


# One faculty per branch

class FacultyProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, limit_choices_to={'role': 'FACULTY'})
    branch = models.CharField(max_length=20, choices=BRANCH_CHOICES)

    def __str__(self):
        return f"{self.user.get_full_name()} - {self.get_branch_display()}"

class AcademicRecord(models.Model):
    # One student can have multiple semesters, so we use ForeignKey
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="academic_records")
    
    semester = models.IntegerField(help_text="e.g., 1, 2, 3...")
    attendance_percentage = models.FloatField(help_text="Percentage out of 100")
    sgpa = models.FloatField(help_text="Semester Grade Point Average (0-10)")
    cgpa = models.FloatField(help_text="Cumulative Grade Point Average (0-10)")
    backlogs_current = models.IntegerField(default=0, help_text="Number of failed subjects in this semester")
    
    # Financial/Social factors often impact dropout rates (optional but great for ML)
    fee_dues = models.BooleanField(default=False, help_text="Does the student have pending fee dues?")
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        # Ensures a student can't have two records for the same semester
        unique_together = ('student', 'semester')

    def __str__(self):
        return f"{self.student.enrollment_number} - Sem {self.semester}"