# predictions/admin.py
from django.contrib import admin

from .models import ModelRetrainingRun, PredictionOutcomeLabel, PredictionReport
import csv
from django.http import HttpResponse
from django.urls import path
from django.utils.html import format_html
from .admin_extra_urls import get_admin_extra_urls

def export_prediction_reports_csv(modeladmin, request, queryset):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="prediction_reports.csv"'
    writer = csv.writer(response)
    writer.writerow(['Student', 'Academic Record', 'Risk Level', 'Risk Score', 'Generated At'])
    for report in queryset:
        writer.writerow([
            report.student,
            report.academic_record,
            report.risk_level,
            report.risk_score,
            report.generated_at
        ])
    return response
export_prediction_reports_csv.short_description = "Download selected as CSV"


class PredictionReportAdmin(admin.ModelAdmin):
    list_display = ('student', 'academic_record', 'risk_level', 'risk_score', 'generated_at')
    list_filter = ('risk_level', 'generated_at')
    actions = [export_prediction_reports_csv]

    def changelist_view(self, request, extra_context=None):
        if extra_context is None:
            extra_context = {}
        extra_context['download_all_csv_url'] = 'download-all-csv/'
        return super().changelist_view(request, extra_context=extra_context)

    def get_urls(self):
        urls = super().get_urls()
        extra_urls = get_admin_extra_urls()
        return extra_urls + urls

admin.site.register(PredictionReport, PredictionReportAdmin)


@admin.register(ModelRetrainingRun)
class ModelRetrainingRunAdmin(admin.ModelAdmin):
    list_display = ('started_at', 'completed_at', 'model_version', 'status', 'triggered_by')
    list_filter = ('status', 'triggered_by')
    search_fields = ('model_version', 'details')


@admin.register(PredictionOutcomeLabel)
class PredictionOutcomeLabelAdmin(admin.ModelAdmin):
    list_display = ('prediction_report', 'actual_outcome', 'labeled_at')
    list_filter = ('actual_outcome', 'labeled_at')
    search_fields = ('prediction_report__student__enrollment_number',)