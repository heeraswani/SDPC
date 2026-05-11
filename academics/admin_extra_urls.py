from django.urls import path
from django.http import HttpResponse
import csv
from .models import AcademicRecord
from django.contrib import messages
from django.shortcuts import redirect
from predictions.models import PredictionReport
from .models import StudentProfile

def download_all_academic_records_csv(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="all_academic_records.csv"'
    writer = csv.writer(response)
    writer.writerow(['Student', 'Semester', 'Attendance %', 'SGPA', 'CGPA', 'Backlogs', 'Fee Dues', 'Created', 'Updated'])
    for record in AcademicRecord.objects.all():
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

def predict_all_students_view(request):
    for student in StudentProfile.objects.all():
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
    messages.success(request, "Predictions generated for all students.")
    return redirect('admin:academics_studentprofile_changelist')

def get_admin_extra_urls():
    return [
        path('download-all-csv/', download_all_academic_records_csv, name='download_all_academic_records_csv'),
        path('predict-all/', predict_all_students_view, name='predict_all_students'),
    ]
