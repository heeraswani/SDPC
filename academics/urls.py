# academics/urls.py
from django.urls import path
from . import views

urlpatterns =[
    path('add-record/<int:student_id>/', views.add_academic_record, name='add_academic_record'),
    path('bulk-import/', views.bulk_import_students, name='bulk_import_students'),
    path('bulk-import/template.csv', views.download_bulk_import_template, name='download_bulk_import_template'),
    path('faculty-assignment-grid/', views.faculty_assignment_grid, name='faculty_assignment_grid'),
    path('predict-all-students-faculty/', views.predict_all_students_faculty, name='predict_all_students_faculty'),
    path('at-risk-insights/', views.at_risk_insights, name='at_risk_insights'),
    path('system-health/', views.system_health, name='system_health'),
    path('student-directory/', views.student_directory, name='student_directory'),
    path('platform-stats/api/', views.platform_stats_api, name='platform_stats_api'),
    path('analytics/branch-risk-scorecard/', views.branch_risk_scorecard, name='branch_risk_scorecard'),
    path('analytics/dropout-watchlist/', views.dropout_watchlist, name='dropout_watchlist'),
    path('analytics/export-snapshot/csv/', views.export_analytics_snapshot_csv, name='export_analytics_snapshot_csv'),
    path('data-explorer/', views.data_explorer, name='data_explorer'),
    path('data-explorer/api/', views.data_explorer_api, name='data_explorer_api'),
    path('data-explorer/export/csv/', views.export_records_csv, name='export_records_csv'),
    path('data-explorer/export/excel/', views.export_records_excel, name='export_records_excel'),
]