from django.urls import path
from django.http import HttpResponse
import csv
from .models import PredictionReport

def download_all_prediction_reports_csv(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="all_prediction_reports.csv"'
    writer = csv.writer(response)
    writer.writerow(['Student', 'Academic Record', 'Risk Level', 'Risk Score', 'Generated At'])
    for report in PredictionReport.objects.all():
        writer.writerow([
            report.student,
            report.academic_record,
            report.risk_level,
            report.risk_score,
            report.generated_at
        ])
    return response

def get_admin_extra_urls():
    return [
        path('download-all-csv/', download_all_prediction_reports_csv, name='download_all_prediction_reports_csv'),
    ]
