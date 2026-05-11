# predictions/models.py
from django.db import models
from academics.models import StudentProfile, AcademicRecord



class PredictionReport(models.Model):
    RISK_CHOICES = (
        ('LOW', 'Low Risk'),
        ('MEDIUM', 'Medium Risk'),
        ('HIGH', 'High Risk'),
    )
    
    # Connects to the student
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='predictions')
    
    # Connects to the specific semester data used to generate this prediction
    academic_record = models.OneToOneField(AcademicRecord, on_delete=models.CASCADE)
    
    risk_level = models.CharField(max_length=10, choices=RISK_CHOICES)
    risk_score = models.FloatField(help_text="Probability score (e.g., 0.85 means 85% risk)")
    generated_at = models.DateTimeField(auto_now_add=True)
    feature_contributions = models.JSONField(null=True, blank=True, help_text="Stores feature importance/contribution for this prediction.")

    def __str__(self):
        return f"{self.student.enrollment_number} - {self.get_risk_level_display()} ({self.risk_score * 100}%)"


class ModelRetrainingRun(models.Model):
    STATUS_CHOICES = (
        ('SUCCESS', 'Success'),
        ('FAILED', 'Failed'),
    )

    triggered_by = models.CharField(max_length=64, default='system')
    model_version = models.CharField(max_length=64, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    started_at = models.DateTimeField()
    completed_at = models.DateTimeField()
    details = models.TextField(blank=True)

    class Meta:
        ordering = ('-started_at',)

    def __str__(self):
        version = self.model_version or 'unknown'
        return f'{version} - {self.status} at {self.started_at:%Y-%m-%d %H:%M}'


class PredictionOutcomeLabel(models.Model):
    OUTCOME_CHOICES = (
        ('RETAINED', 'Retained'),
        ('DROPPED', 'Dropped'),
    )

    prediction_report = models.OneToOneField(
        PredictionReport,
        on_delete=models.CASCADE,
        related_name='outcome_label',
    )
    actual_outcome = models.CharField(max_length=10, choices=OUTCOME_CHOICES)
    labeled_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ('-labeled_at',)

    def __str__(self):
        return f'{self.prediction_report.student.enrollment_number} - {self.actual_outcome}'