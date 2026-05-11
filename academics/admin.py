def predict_all_students(modeladmin, request, queryset):
    for student in queryset:
        latest_record = student.academic_records.order_by('-semester').first()
        if latest_record:
            risk_level = 'LOW' if latest_record.cgpa > 7 else 'HIGH' if latest_record.cgpa < 5 else 'MEDIUM'
            risk_score = round(1 - (latest_record.cgpa / 10), 2)
            PredictionReport.objects.update_or_create(
                student=student,
                academic_record=latest_record,
                defaults={
                    'risk_level': risk_level,
                    'risk_score': risk_score
                }
            )
    modeladmin.message_user(request, f"Predictions generated for {queryset.count()} students.")
predict_all_students.short_description = "Predict selected students"
from django.contrib import admin
from unfold.admin import ModelAdmin, TabularInline

import csv
from django.http import HttpResponse
from .models import StudentProfile, AcademicRecord, FacultyProfile
from django.urls import path
from .admin_extra_urls import get_admin_extra_urls
from predictions.models import PredictionReport
from django.db.models import Max

class AcademicRecordInline(TabularInline): # Modern inline
    model = AcademicRecord
    extra = 1


@admin.register(StudentProfile)
class StudentProfileAdmin(ModelAdmin):
    inlines = [AcademicRecordInline]
    list_display = ('user', 'enrollment_number', 'branch', 'batch_year', 'gender')

@admin.register(FacultyProfile)
class FacultyProfileAdmin(ModelAdmin):
    list_display = ('user', 'branch')


def export_academic_records_csv(modeladmin, request, queryset):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="academic_records.csv"'
    writer = csv.writer(response)
    writer.writerow(['Student', 'Semester', 'Attendance %', 'SGPA', 'CGPA', 'Backlogs', 'Fee Dues', 'Created', 'Updated'])
    for record in queryset:
        writer.writerow([
            record.student,
            record.semester,
            record.attendance_percentage,
            record.sgpa,
            record.cgpa,
            record.backlogs_current,
            record.fee_dues,
            record.created_at,
            record.updated_at
        ])
    return response
export_academic_records_csv.short_description = "Download selected as CSV"

@admin.register(AcademicRecord)
class AcademicRecordAdmin(ModelAdmin):
    actions = [export_academic_records_csv]

    def changelist_view(self, request, extra_context=None):
        if extra_context is None:
            extra_context = {}
        extra_context['download_all_csv_url'] = 'download-all-csv/'
        return super().changelist_view(request, extra_context=extra_context)

    def get_urls(self):
        urls = super().get_urls()
        extra_urls = get_admin_extra_urls()
        return extra_urls + urls