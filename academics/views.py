# academics/views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from .models import StudentProfile, FacultyProfile, FacultyAssignment, BRANCH_CHOICES, AcademicRecord
from .forms import AcademicRecordForm, BulkStudentCSVUploadForm
from django.contrib import messages
from predictions.models import PredictionReport, ModelRetrainingRun, PredictionOutcomeLabel

from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse, HttpResponse
from django.db import transaction
from django.db.models import Count, OuterRef, Subquery, Q
from django.db.models.functions import TruncWeek
from django.core.paginator import Paginator
from django.utils.timezone import now
from django.utils import timezone
from django.contrib.auth import get_user_model
from django.conf import settings
from datetime import timedelta
from counseling.models import CounselingSession

import pandas as pd
import os
import json
from import_export import resources
from tablib import Dataset

from accounts.decorators import allowed_users


class AcademicRecordImportResource(resources.ModelResource):
    class Meta:
        model = AcademicRecord
        fields = (
            'student',
            'semester',
            'attendance_percentage',
            'sgpa',
            'cgpa',
            'backlogs_current',
            'fee_dues',
        )
        import_id_fields = ('student', 'semester')
        skip_unchanged = True
        report_skipped = True

@login_required
def add_academic_record(request, student_id):

    # Only faculty should add marks
    if request.user.role != 'FACULTY':
        return redirect('login')

    student = get_object_or_404(StudentProfile, id=student_id)

    # Ensure only the faculty assigned to this branch can add marks
    try:
        faculty_profile = FacultyProfile.objects.get(user=request.user)
    except FacultyProfile.DoesNotExist:
        return redirect('login')
    if student.branch != faculty_profile.branch:
        return render(request, 'academics/add_record.html', {
            'form': None,
            'student': student,
            'error': 'You are not authorized to add marks for this branch.'
        })

    if request.method == 'POST':
        form = AcademicRecordForm(request.POST)
        if form.is_valid():
            record = form.save(commit=False)
            record.student = student # Link the record to this specific student
            record.save()
            return redirect('faculty_dashboard') # Go back to dashboard after saving
    else:
        form = AcademicRecordForm()

    return render(request, 'academics/add_record.html', {'form': form, 'student': student})

def faculty_assignment_grid(request):
    # Build a structure: {branch: [(semester, faculty_name), ...]}
    grid = {}
    for branch_code, branch_name in BRANCH_CHOICES:
        semesters = []
        for sem in range(1, 7):
            assignment = FacultyAssignment.objects.filter(branch=branch_code, semester=sem).first()
            faculty_name = assignment.faculty.user.get_full_name() if assignment else 'Unassigned'
            semesters.append({'semester': sem, 'faculty': faculty_name})
        grid[branch_name] = semesters
    return render(request, 'academics/faculty_assignment_grid.html', {'grid': grid})

@csrf_exempt
@login_required
def predict_all_students_faculty(request):
    from .models import StudentProfile
    from predictions.utils import predict_risk_for_student
    if request.method == 'POST':
        students = StudentProfile.objects.all()
        for student in students:
            # Use the same trained-model prediction service as individual prediction.
            predict_risk_for_student(student)
        messages.success(request, "Predictions generated for all students.")
    return redirect('faculty_dashboard')


@login_required
@allowed_users(allowed_roles=['ADMIN', 'FACULTY'])
def bulk_import_students(request):
    if request.method == 'POST':
        form = BulkStudentCSVUploadForm(request.POST, request.FILES)
        if form.is_valid():
            uploaded_file = form.cleaned_data['csv_file']
            if not uploaded_file.name.lower().endswith('.csv'):
                messages.error(request, 'Please upload a valid CSV file.')
                return redirect('bulk_import_students')

            try:
                dataset = Dataset().load(uploaded_file.read().decode('utf-8'), format='csv')
                created_count = 0
                updated_count = 0
                user_model = get_user_model()
                resource = AcademicRecordImportResource()
                record_dataset = Dataset(
                    headers=[
                        'student',
                        'semester',
                        'attendance_percentage',
                        'sgpa',
                        'cgpa',
                        'backlogs_current',
                        'fee_dues',
                    ]
                )

                with transaction.atomic():
                    for row in dataset.dict:
                        enrollment = str((row.get('enrollment_number') or '')).strip()
                        if not enrollment:
                            continue

                        email = str((row.get('email') or '')).strip() or f'{enrollment.lower()}@student.local'
                        username = str((row.get('username') or enrollment)).strip()
                        first_name = str((row.get('first_name') or '')).strip()
                        last_name = str((row.get('last_name') or '')).strip()
                        branch = str((row.get('branch') or '')).strip().upper()
                        batch_year = int(row.get('batch_year'))

                        user, user_created = user_model.objects.get_or_create(
                            username=username,
                            defaults={
                                'email': email,
                                'first_name': first_name,
                                'last_name': last_name,
                                'role': 'STUDENT',
                            }
                        )
                        if not user_created:
                            changed = False
                            if email and user.email != email:
                                user.email = email
                                changed = True
                            if first_name and user.first_name != first_name:
                                user.first_name = first_name
                                changed = True
                            if last_name and user.last_name != last_name:
                                user.last_name = last_name
                                changed = True
                            if user.role != 'STUDENT':
                                user.role = 'STUDENT'
                                changed = True
                            if changed:
                                user.save()

                        student_profile, profile_created = StudentProfile.objects.get_or_create(
                            enrollment_number=enrollment,
                            defaults={
                                'user': user,
                                'branch': branch,
                                'batch_year': batch_year,
                            }
                        )
                        if not profile_created:
                            profile_changed = False
                            if student_profile.user_id != user.id:
                                student_profile.user = user
                                profile_changed = True
                            if branch and student_profile.branch != branch:
                                student_profile.branch = branch
                                profile_changed = True
                            if student_profile.batch_year != batch_year:
                                student_profile.batch_year = batch_year
                                profile_changed = True
                            if profile_changed:
                                student_profile.save()

                        record_dataset.append([
                            student_profile.id,
                            int(row.get('semester')),
                            float(row.get('attendance_percentage')),
                            float(row.get('sgpa')),
                            float(row.get('cgpa')),
                            int(row.get('backlogs_current') or 0),
                            str((row.get('fee_dues') or 'false')).strip().lower() in ('1', 'true', 'yes', 'y'),
                        ])

                        if profile_created or user_created:
                            created_count += 1
                        else:
                            updated_count += 1

                    dry_run = resource.import_data(record_dataset, dry_run=True, raise_errors=True)
                    if dry_run.has_errors():
                        raise ValueError('Invalid academic record rows in uploaded CSV.')
                    resource.import_data(record_dataset, dry_run=False, raise_errors=True)

                messages.success(
                    request,
                    f'Bulk import completed. Created: {created_count}, Updated: {updated_count}.'
                )
                return redirect('bulk_import_students')
            except Exception as exc:
                messages.error(request, f'Bulk import failed: {exc}')
                return redirect('bulk_import_students')
    else:
        form = BulkStudentCSVUploadForm()

    return render(request, 'academics/bulk_import_students.html', {'form': form})


@login_required
@allowed_users(allowed_roles=['ADMIN', 'FACULTY'])
def download_bulk_import_template(request):
    sample_rows = [
        {
            'enrollment_number': 'CSE2026001',
            'email': 'student001@example.edu',
            'username': 'student001',
            'first_name': 'Aarav',
            'last_name': 'Sharma',
            'branch': 'CSE',
            'batch_year': 2026,
            'semester': 1,
            'attendance_percentage': 86.5,
            'sgpa': 8.1,
            'cgpa': 8.1,
            'backlogs_current': 0,
            'fee_dues': 'false',
        },
        {
            'enrollment_number': 'IT2025002',
            'email': 'student002@example.edu',
            'username': 'student002',
            'first_name': 'Diya',
            'last_name': 'Reddy',
            'branch': 'IT',
            'batch_year': 2025,
            'semester': 2,
            'attendance_percentage': 68.2,
            'sgpa': 6.0,
            'cgpa': 6.4,
            'backlogs_current': 2,
            'fee_dues': 'true',
        },
    ]
    df = pd.DataFrame(sample_rows)
    csv_bytes = df.to_csv(index=False).encode('utf-8')
    filename = f"bulk_import_template_{now().strftime('%Y%m%d_%H%M%S')}.csv"
    resp = HttpResponse(csv_bytes, content_type='text/csv; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    return resp


@login_required
def at_risk_insights(request):
    return allowed_users(allowed_roles=['ADMIN', 'FACULTY', 'COUNSELOR'])(_at_risk_insights_impl)(request)


def _at_risk_insights_impl(request):
    latest_report = (
        PredictionReport.objects
        .filter(student=OuterRef('student'))
        .order_by('-generated_at')
    )
    latest_qs = (
        PredictionReport.objects
        .filter(pk=Subquery(latest_report.values('pk')[:1]))
        .select_related('student', 'student__user', 'academic_record')
    )

    branch_summary = []
    for branch_code, branch_display in BRANCH_CHOICES:
        branch_qs = latest_qs.filter(student__branch=branch_code)
        total = branch_qs.count()
        high = branch_qs.filter(risk_level='HIGH').count()
        high_pct = round((high * 100.0 / total), 1) if total else 0.0
        branch_summary.append({
            'branch_code': branch_code,
            'branch_display': branch_display,
            'total_students': total,
            'high_risk_students': high,
            'high_risk_pct': high_pct,
        })

    top_high = latest_qs.filter(risk_level='HIGH').order_by('-risk_score')[:30]
    top_students = []
    for report in top_high:
        student = report.student
        user = student.user
        record = report.academic_record
        full_name = (user.get_full_name() or user.username or student.enrollment_number).strip()
        top_students.append({
            'name': full_name,
            'enrollment_number': student.enrollment_number,
            'branch': student.get_branch_display(),
            'semester': record.semester,
            'attendance_percentage': record.attendance_percentage,
            'cgpa': record.cgpa,
            'backlogs_current': record.backlogs_current,
            'fee_dues': bool(record.fee_dues),
            'risk_score_pct': round(float(report.risk_score or 0.0) * 100, 1),
        })

    context = {
        'generated_at': now(),
        'branch_summary': branch_summary,
        'top_students': top_students,
    }
    return render(request, 'academics/at_risk_insights.html', context)


@login_required
def system_health(request):
    return allowed_users(allowed_roles=['ADMIN'])(_system_health_impl)(request)


def _system_health_impl(request):
    user_model = get_user_model()
    role_counts = {
        'ADMIN': user_model.objects.filter(role='ADMIN').count(),
        'FACULTY': user_model.objects.filter(role='FACULTY').count(),
        'COUNSELOR': user_model.objects.filter(role='COUNSELOR').count(),
        'STUDENT': user_model.objects.filter(role='STUDENT').count(),
    }
    latest_retrain = ModelRetrainingRun.objects.order_by('-started_at').first()
    db_path = os.path.join(settings.BASE_DIR, 'db.sqlite3')
    db_size_mb = None
    if os.path.exists(db_path):
        try:
            db_size_mb = round(os.path.getsize(db_path) / (1024 * 1024), 2)
        except Exception:
            db_size_mb = None
    context = {
        'generated_at': now(),
        'role_counts': role_counts,
        'total_students': StudentProfile.objects.count(),
        'total_academic_records': AcademicRecord.objects.count(),
        'total_predictions': PredictionReport.objects.count(),
        'latest_retrain': latest_retrain,
        'db_size_mb': db_size_mb,
    }
    return render(request, 'academics/system_health.html', context)


@login_required
def student_directory(request):
    return allowed_users(allowed_roles=['ADMIN', 'FACULTY', 'COUNSELOR'])(_student_directory_impl)(request)


def _student_directory_impl(request):
    query = (request.GET.get('q') or '').strip()
    branch = (request.GET.get('branch') or '').strip().upper()
    qs = StudentProfile.objects.select_related('user').order_by('enrollment_number')
    if query:
        qs = qs.filter(
            Q(enrollment_number__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(user__username__icontains=query)
        )
    if branch:
        qs = qs.filter(branch=branch)

    paginator = Paginator(qs, 25)
    page_obj = paginator.get_page(request.GET.get('page'))
    context = {
        'query': query,
        'selected_branch': branch,
        'branch_choices': BRANCH_CHOICES,
        'page_obj': page_obj,
    }
    return render(request, 'academics/student_directory.html', context)


@login_required
def platform_stats_api(request):
    return allowed_users(allowed_roles=['ADMIN'])(_platform_stats_api_impl)(request)


def _platform_stats_api_impl(request):
    latest_report = (
        PredictionReport.objects
        .filter(student=OuterRef('student'))
        .order_by('-generated_at')
    )
    latest_qs = PredictionReport.objects.filter(pk=Subquery(latest_report.values('pk')[:1]))
    risk_counts = {'LOW': 0, 'MEDIUM': 0, 'HIGH': 0}
    for risk in risk_counts.keys():
        risk_counts[risk] = latest_qs.filter(risk_level=risk).count()
    payload = {
        'generated_at': now().isoformat(),
        'students': StudentProfile.objects.count(),
        'academic_records': AcademicRecord.objects.count(),
        'latest_prediction_risk_counts': risk_counts,
    }
    return JsonResponse(payload)


@login_required
def branch_risk_scorecard(request):
    return allowed_users(allowed_roles=['ADMIN', 'FACULTY', 'COUNSELOR'])(_branch_risk_scorecard_impl)(request)


def _branch_risk_scorecard_impl(request):
    latest_report = (
        PredictionReport.objects
        .filter(student=OuterRef('student'))
        .order_by('-generated_at')
    )
    latest_qs = (
        PredictionReport.objects
        .filter(pk=Subquery(latest_report.values('pk')[:1]))
        .select_related('student')
    )
    scorecard_rows = []
    for branch_code, branch_display in BRANCH_CHOICES:
        bq = latest_qs.filter(student__branch=branch_code)
        total = bq.count()
        low = bq.filter(risk_level='LOW').count()
        medium = bq.filter(risk_level='MEDIUM').count()
        high = bq.filter(risk_level='HIGH').count()
        risk_index = round(((medium * 1.0) + (high * 2.0)) / total, 2) if total else 0.0
        high_pct = round((high * 100.0 / total), 1) if total else 0.0
        scorecard_rows.append({
            'branch_code': branch_code,
            'branch_display': branch_display,
            'total': total,
            'low': low,
            'medium': medium,
            'high': high,
            'high_pct': high_pct,
            'risk_index': risk_index,
        })
    scorecard_rows.sort(key=lambda x: (-x['risk_index'], -x['high_pct'], x['branch_code']))
    context = {
        'generated_at': now(),
        'scorecard_rows': scorecard_rows,
    }
    return render(request, 'academics/branch_risk_scorecard.html', context)


@login_required
def dropout_watchlist(request):
    return allowed_users(allowed_roles=['ADMIN', 'FACULTY', 'COUNSELOR'])(_dropout_watchlist_impl)(request)


def _dropout_watchlist_impl(request):
    attendance_threshold = _parse_int(request.GET.get('attendance_threshold'))
    cgpa_threshold_raw = request.GET.get('cgpa_threshold')
    backlogs_threshold = _parse_int(request.GET.get('backlogs_threshold'))
    include_fee_dues = (request.GET.get('include_fee_dues') or '1').strip() == '1'

    if attendance_threshold is None:
        attendance_threshold = 70
    if backlogs_threshold is None:
        backlogs_threshold = 2
    try:
        cgpa_threshold = float(cgpa_threshold_raw) if cgpa_threshold_raw is not None else 6.0
    except Exception:
        cgpa_threshold = 6.0

    rows = []
    students = StudentProfile.objects.select_related('user').all()
    for student in students:
        rec = student.academic_records.order_by('-semester').first()
        if not rec:
            continue
        reasons = []
        severity = 0
        if float(rec.attendance_percentage or 0.0) < attendance_threshold:
            reasons.append('Low attendance')
            severity += 2
        if float(rec.cgpa or 0.0) < cgpa_threshold:
            reasons.append('Low CGPA')
            severity += 2
        if int(rec.backlogs_current or 0) >= backlogs_threshold:
            reasons.append('Backlogs')
            severity += 2
        if include_fee_dues and bool(rec.fee_dues):
            reasons.append('Fee dues')
            severity += 1
        if severity == 0:
            continue
        rows.append({
            'name': (student.user.get_full_name() or student.user.username or student.enrollment_number).strip(),
            'enrollment_number': student.enrollment_number,
            'branch': student.get_branch_display(),
            'semester': rec.semester,
            'attendance_percentage': rec.attendance_percentage,
            'cgpa': rec.cgpa,
            'backlogs_current': rec.backlogs_current,
            'fee_dues': bool(rec.fee_dues),
            'severity': severity,
            'reasons': ', '.join(reasons),
        })
    rows.sort(key=lambda x: (-x['severity'], x['cgpa'], x['attendance_percentage']))
    context = {
        'generated_at': now(),
        'rows': rows[:150],
        'attendance_threshold': attendance_threshold,
        'cgpa_threshold': cgpa_threshold,
        'backlogs_threshold': backlogs_threshold,
        'include_fee_dues': include_fee_dues,
    }
    return render(request, 'academics/dropout_watchlist.html', context)


@login_required
def export_analytics_snapshot_csv(request):
    return allowed_users(allowed_roles=['ADMIN', 'FACULTY', 'COUNSELOR'])(_export_analytics_snapshot_csv_impl)(request)


def _export_analytics_snapshot_csv_impl(request):
    latest_report = (
        PredictionReport.objects
        .filter(student=OuterRef('student'))
        .order_by('-generated_at')
    )
    latest_qs = PredictionReport.objects.filter(pk=Subquery(latest_report.values('pk')[:1]))
    rows = []
    for branch_code, branch_display in BRANCH_CHOICES:
        bq = latest_qs.filter(student__branch=branch_code)
        total = bq.count()
        low = bq.filter(risk_level='LOW').count()
        medium = bq.filter(risk_level='MEDIUM').count()
        high = bq.filter(risk_level='HIGH').count()
        high_pct = round((high * 100.0 / total), 1) if total else 0.0
        rows.append({
            'branch_code': branch_code,
            'branch_display': branch_display,
            'total_students': total,
            'low_risk': low,
            'medium_risk': medium,
            'high_risk': high,
            'high_risk_pct': high_pct,
            'generated_at': now(),
        })
    df = pd.DataFrame(rows)
    csv_bytes = df.to_csv(index=False).encode('utf-8')
    filename = f"analytics_snapshot_{now().strftime('%Y%m%d_%H%M%S')}.csv"
    resp = HttpResponse(csv_bytes, content_type='text/csv; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    return resp


# ─────────────────────────────────────────────────────────────────────────────
# Data Explorer (summary stats, charts, export)
# ─────────────────────────────────────────────────────────────────────────────
def _parse_int(value):
    try:
        return int(value)
    except Exception:
        return None


def _get_filters_from_request(request):
    branch = (request.GET.get('branch') or '').strip() or None
    batch_year = _parse_int(request.GET.get('batch_year'))
    semester = _parse_int(request.GET.get('semester'))
    risk_level = (request.GET.get('risk_level') or '').strip().upper() or None
    if risk_level not in (None, 'LOW', 'MEDIUM', 'HIGH'):
        risk_level = None
    return {
        'branch': branch,
        'batch_year': batch_year,
        'semester': semester,
        'risk_level': risk_level,
        # Keep explorer consistent with admin dashboard: latest per student
        'view': 'students',
    }


def _records_queryset(filters):
    qs = (
        AcademicRecord.objects
        .select_related('student')
        .all()
    )
    if filters['branch']:
        qs = qs.filter(student__branch=filters['branch'])
    if filters['batch_year']:
        qs = qs.filter(student__batch_year=filters['batch_year'])
    if filters['semester']:
        qs = qs.filter(semester=filters['semester'])
    return qs


def _prediction_queryset(filters):
    qs = (
        PredictionReport.objects
        .select_related('student', 'academic_record')
        .all()
    )
    if filters['branch']:
        qs = qs.filter(student__branch=filters['branch'])
    if filters['batch_year']:
        qs = qs.filter(student__batch_year=filters['batch_year'])
    if filters['semester']:
        qs = qs.filter(academic_record__semester=filters['semester'])
    if filters['risk_level']:
        qs = qs.filter(risk_level=filters['risk_level'])
    return qs


def _df_from_records(filters):
    """
    Build a dataframe for the explorer.

    view=students: one row per student (latest prediction per student) to match admin dashboard counts.
    view=records:  one row per academic record (may include multiple rows per student across semesters).
    """
    view_mode = filters.get('view') or 'students'

    if view_mode == 'students':
        # Latest PredictionReport per student (same concept as admin dashboard)
        latest_report = (
            PredictionReport.objects
            .filter(student=OuterRef('student'))
            .order_by('-generated_at')
        )
        qs = (
            PredictionReport.objects
            .filter(pk=Subquery(latest_report.values('pk')[:1]))
            .select_related('student', 'academic_record')
        )
        if filters['branch']:
            qs = qs.filter(student__branch=filters['branch'])
        if filters['batch_year']:
            qs = qs.filter(student__batch_year=filters['batch_year'])
        # If semester filter is set, only keep students whose latest prediction corresponds to that semester
        if filters['semester']:
            qs = qs.filter(academic_record__semester=filters['semester'])
        if filters['risk_level']:
            qs = qs.filter(risk_level=filters['risk_level'])

        rows = []
        for p in qs.values(
            'student__enrollment_number',
            'student__branch',
            'student__batch_year',
            'academic_record__id',
            'academic_record__semester',
            'academic_record__attendance_percentage',
            'academic_record__sgpa',
            'academic_record__cgpa',
            'academic_record__backlogs_current',
            'academic_record__fee_dues',
            'academic_record__created_at',
            'risk_level',
            'risk_score',
            'generated_at',
        ):
            rows.append({
                'record_id': p['academic_record__id'],
                'enrollment_number': p['student__enrollment_number'],
                'branch': p['student__branch'],
                'batch_year': p['student__batch_year'],
                'semester': p['academic_record__semester'],
                'attendance_percentage': p['academic_record__attendance_percentage'],
                'sgpa': p['academic_record__sgpa'],
                'cgpa': p['academic_record__cgpa'],
                'backlogs_current': p['academic_record__backlogs_current'],
                'fee_dues': bool(p['academic_record__fee_dues']),
                'record_created_at': p['academic_record__created_at'],
                'risk_level': p['risk_level'],
                'risk_score': p['risk_score'],
                'risk_generated_at': p['generated_at'],
            })
        return pd.DataFrame(rows)

    # Fallback: keep behavior stable even if view_mode changes unexpectedly
    return pd.DataFrame([])


def _summary_stats(df):
    numeric_cols = ['attendance_percentage', 'sgpa', 'cgpa', 'backlogs_current', 'risk_score']
    stats = {}
    for col in numeric_cols:
        if col not in df.columns or df.empty:
            stats[col] = {'count': 0, 'mean': None, 'median': None, 'mode': None, 'min': None, 'max': None}
            continue
        series = pd.to_numeric(df[col], errors='coerce').dropna()
        if series.empty:
            stats[col] = {'count': 0, 'mean': None, 'median': None, 'mode': None, 'min': None, 'max': None}
            continue
        mode_vals = series.mode()
        stats[col] = {
            'count': int(series.shape[0]),
            'mean': float(series.mean()),
            'median': float(series.median()),
            'mode': float(mode_vals.iloc[0]) if not mode_vals.empty else None,
            'min': float(series.min()),
            'max': float(series.max()),
        }
    return stats


@login_required
def data_explorer(request):
    # wrap in role-check without changing global decorator usage style
    return allowed_users(allowed_roles=['ADMIN', 'FACULTY', 'COUNSELOR'])(_data_explorer_impl)(request)


def _data_explorer_impl(request):
    filters = _get_filters_from_request(request)
    df = _df_from_records(filters)

    # Risk distribution (pie)
    risk_counts = {'LOW': 0, 'MEDIUM': 0, 'HIGH': 0, 'UNKNOWN': 0}
    if not df.empty and 'risk_level' in df.columns:
        for k, v in df['risk_level'].fillna('UNKNOWN').value_counts().to_dict().items():
            risk_counts[str(k).upper()] = int(v)

    # Trend: risk counts by semester (line)
    trend = []
    if not df.empty:
        tmp = df.copy()
        tmp['risk_level'] = tmp['risk_level'].fillna('UNKNOWN')
        grouped = (
            tmp.groupby(['semester', 'risk_level'])
            .size()
            .reset_index(name='count')
            .sort_values(['semester', 'risk_level'])
        )
        semesters = sorted(tmp['semester'].dropna().unique().tolist())
        for sem in semesters:
            row = {'semester': int(sem), 'LOW': 0, 'MEDIUM': 0, 'HIGH': 0, 'UNKNOWN': 0}
            for _, g in grouped[grouped['semester'] == sem].iterrows():
                row[str(g['risk_level']).upper()] = int(g['count'])
            trend.append(row)

    # Bar: high-risk by branch
    branch_high = []
    if not df.empty:
        tmp = df[df['risk_level'] == 'HIGH']
        counts = tmp.groupby('branch').size().to_dict()
        for code, display in BRANCH_CHOICES:
            branch_high.append({'branch': code, 'branch_display': display, 'high': int(counts.get(code, 0))})

    # Cohort segmentation: risk by batch year and gender
    cohort_by_batch = []
    if not df.empty:
        # By batch
        by_batch = df.copy()
        by_batch['risk_level'] = by_batch['risk_level'].fillna('UNKNOWN')
        batch_pivot = (
            by_batch.groupby(['batch_year', 'risk_level'])
            .size()
            .reset_index(name='count')
        )
        for y in sorted(by_batch['batch_year'].dropna().unique().tolist()):
            row = {'batch_year': int(y), 'LOW': 0, 'MEDIUM': 0, 'HIGH': 0, 'UNKNOWN': 0}
            for _, r in batch_pivot[batch_pivot['batch_year'] == y].iterrows():
                row[str(r['risk_level']).upper()] = int(r['count'])
            cohort_by_batch.append(row)

    # KPI metrics
    kpis = {
        'avg_attendance': None,
        'avg_sgpa': None,
        'avg_cgpa': None,
        'avg_backlogs': None,
        'high_risk_pct': None,
    }
    if not df.empty:
        for col, key in [
            ('attendance_percentage', 'avg_attendance'),
            ('sgpa', 'avg_sgpa'),
            ('cgpa', 'avg_cgpa'),
            ('backlogs_current', 'avg_backlogs'),
        ]:
            if col in df.columns:
                s = pd.to_numeric(df[col], errors='coerce').dropna()
                if not s.empty:
                    kpis[key] = float(s.mean())
        total_known = int((df['risk_level'].notna()).sum()) if 'risk_level' in df.columns else 0
        if total_known:
            high = int((df['risk_level'] == 'HIGH').sum())
            kpis['high_risk_pct'] = float(high * 100.0 / total_known)

    # Heatmap data: high-risk count by (branch, semester)
    heatmap = {'branches': [], 'semesters': [], 'cells': []}
    if not df.empty:
        branches = [code for code, _ in BRANCH_CHOICES]
        semesters = sorted(df['semester'].dropna().unique().tolist())
        pivot = (
            df[df['risk_level'] == 'HIGH']
            .groupby(['branch', 'semester'])
            .size()
            .to_dict()
        )
        heatmap['branches'] = branches
        heatmap['semesters'] = [int(s) for s in semesters]
        heatmap['cells'] = [
            [int(pivot.get((b, s), 0)) for s in semesters]
            for b in branches
        ]

    # Intervention effectiveness analytics (before/after counseling sessions)
    severity = {'LOW': 0, 'MEDIUM': 1, 'HIGH': 2}
    intervention_outcomes = {'IMPROVED': 0, 'UNCHANGED': 0, 'WORSENED': 0}
    sessions = CounselingSession.objects.select_related('student').order_by('-session_date')[:400]
    for session in sessions:
        student_predictions = PredictionReport.objects.filter(student=session.student).order_by('generated_at')
        before = student_predictions.filter(generated_at__date__lte=session.session_date).last()
        after = student_predictions.filter(generated_at__date__gt=session.session_date).first()
        if not before or not after:
            continue
        before_score = severity.get(before.risk_level, 0)
        after_score = severity.get(after.risk_level, 0)
        if after_score < before_score:
            intervention_outcomes['IMPROVED'] += 1
        elif after_score == before_score:
            intervention_outcomes['UNCHANGED'] += 1
        else:
            intervention_outcomes['WORSENED'] += 1
    if sum(intervention_outcomes.values()) == 0:
        # Fallback for demos/early deployments: compare earliest vs latest prediction per student.
        student_ids = PredictionReport.objects.values_list('student_id', flat=True).distinct()
        for sid in student_ids:
            student_preds = PredictionReport.objects.filter(student_id=sid).order_by('generated_at')
            if student_preds.count() < 2:
                continue
            before = student_preds.first()
            after = student_preds.last()
            before_score = severity.get(before.risk_level, 0)
            after_score = severity.get(after.risk_level, 0)
            if after_score < before_score:
                intervention_outcomes['IMPROVED'] += 1
            elif after_score == before_score:
                intervention_outcomes['UNCHANGED'] += 1
            else:
                intervention_outcomes['WORSENED'] += 1

    # Prediction distribution drift over last 8 weeks.
    # Fallback: if the recent window is empty, use the latest available 8-week window.
    now_dt = timezone.now()
    start_date = now_dt - timedelta(weeks=8)
    weekly_dist = list(
        PredictionReport.objects
        .filter(generated_at__gte=start_date)
        .annotate(week=TruncWeek('generated_at'))
        .values('week', 'risk_level')
        .annotate(total=Count('id'))
        .order_by('week')
    )
    if not weekly_dist:
        latest_report = PredictionReport.objects.order_by('-generated_at').first()
        if latest_report:
            fallback_start = latest_report.generated_at - timedelta(weeks=8)
            weekly_dist = list(
                PredictionReport.objects
                .filter(generated_at__gte=fallback_start, generated_at__lte=latest_report.generated_at)
                .annotate(week=TruncWeek('generated_at'))
                .values('week', 'risk_level')
                .annotate(total=Count('id'))
                .order_by('week')
            )
    drift_map = {}
    for row in weekly_dist:
        week_key = row['week'].strftime('%d %b')
        if week_key not in drift_map:
            drift_map[week_key] = {'LOW': 0, 'MEDIUM': 0, 'HIGH': 0}
        drift_map[week_key][row['risk_level']] = int(row['total'])
    drift_labels = list(drift_map.keys())
    drift_data = {
        'LOW': [drift_map[w]['LOW'] for w in drift_labels],
        'MEDIUM': [drift_map[w]['MEDIUM'] for w in drift_labels],
        'HIGH': [drift_map[w]['HIGH'] for w in drift_labels],
    }

    # Alert spikes by branch (this week vs previous week).
    # Fallback: if no recent predictions, anchor the window at latest available prediction date.
    anchor_date = timezone.now()
    recent_prediction_exists = PredictionReport.objects.filter(
        generated_at__gte=anchor_date - timedelta(days=14)
    ).exists()
    if not recent_prediction_exists:
        latest_report = PredictionReport.objects.order_by('-generated_at').first()
        if latest_report:
            anchor_date = latest_report.generated_at
    week_start = anchor_date - timedelta(days=7)
    prev_week_start = anchor_date - timedelta(days=14)
    high_risk_by_branch = (
        PredictionReport.objects
        .filter(risk_level='HIGH', generated_at__gte=prev_week_start)
        .values('student__branch')
        .annotate(
            this_week=Count('id', filter=Q(generated_at__gte=week_start)),
            previous_week=Count('id', filter=Q(generated_at__lt=week_start)),
        )
    )
    spikes_by_branch = []
    counts_lookup = {r['student__branch']: r for r in high_risk_by_branch}
    for code, display in BRANCH_CHOICES:
        row = counts_lookup.get(code, {})
        this_week = int(row.get('this_week', 0))
        previous_week = int(row.get('previous_week', 0))
        delta = this_week - previous_week
        spikes_by_branch.append({
            'branch': display,
            'this_week': this_week,
            'previous_week': previous_week,
            'delta': delta,
            'is_spike': delta >= 3,
        })
    spikes_by_branch.sort(
        key=lambda item: (-int(item['is_spike']), -item['delta'], -item['this_week'], item['branch'])
    )
    spikes_has_activity = any((row['this_week'] > 0 or row['previous_week'] > 0) for row in spikes_by_branch)
    spikes_by_branch_display = (
        [row for row in spikes_by_branch if (row['this_week'] > 0 or row['previous_week'] > 0)]
        if spikes_has_activity
        else []
    )

    # Retraining history and active model version
    retraining_runs = list(ModelRetrainingRun.objects.all()[:5])
    model_meta_path = os.path.join(settings.BASE_DIR, 'predictions', 'ml_models', 'model_meta.json')
    model_version = 'unknown'
    if os.path.exists(model_meta_path):
        try:
            with open(model_meta_path, 'r', encoding='utf-8') as meta_file:
                meta = json.load(meta_file)
            model_version = str(meta.get('model_version') or meta.get('best_params') or 'available')
        except Exception:
            model_version = 'available'

    # Outcome analytics + threshold tuning
    def normalize_risk_score(score):
        score = float(score or 0.0)
        return score / 100.0 if score > 1.0 else score

    threshold_pct = request.GET.get('threshold', '60')
    try:
        threshold_pct = int(threshold_pct)
    except ValueError:
        threshold_pct = 60
    threshold_pct = min(max(threshold_pct, 10), 95)
    threshold = threshold_pct / 100.0

    outcome_qs = PredictionOutcomeLabel.objects.select_related('prediction_report__student')
    outcome_proxy_used = False
    confusion_matrix = {'TP': 0, 'FP': 0, 'TN': 0, 'FN': 0}
    branch_stats = {}
    for code, display in BRANCH_CHOICES:
        branch_stats[code] = {'branch': display, 'tp': 0, 'fp': 0, 'fn': 0}

    for outcome in outcome_qs:
        report = outcome.prediction_report
        predicted_positive = normalize_risk_score(report.risk_score) >= threshold
        actual_positive = (outcome.actual_outcome == 'DROPPED')
        if predicted_positive and actual_positive:
            confusion_matrix['TP'] += 1
            if report.student.branch in branch_stats:
                branch_stats[report.student.branch]['tp'] += 1
        elif predicted_positive and not actual_positive:
            confusion_matrix['FP'] += 1
            if report.student.branch in branch_stats:
                branch_stats[report.student.branch]['fp'] += 1
        elif not predicted_positive and actual_positive:
            confusion_matrix['FN'] += 1
            if report.student.branch in branch_stats:
                branch_stats[report.student.branch]['fn'] += 1
        else:
            confusion_matrix['TN'] += 1

    if outcome_qs.count() == 0:
        # Fallback when no human labels exist: derive proxy outcomes from academic stress signals.
        outcome_proxy_used = True
        proxy_qs = (
            PredictionReport.objects
            .select_related('student', 'academic_record')
            .all()
        )
        if filters['branch']:
            proxy_qs = proxy_qs.filter(student__branch=filters['branch'])
        if filters['batch_year']:
            proxy_qs = proxy_qs.filter(student__batch_year=filters['batch_year'])
        if filters['semester']:
            proxy_qs = proxy_qs.filter(academic_record__semester=filters['semester'])
        if filters['risk_level']:
            proxy_qs = proxy_qs.filter(risk_level=filters['risk_level'])

        for report in proxy_qs:
            rec = report.academic_record
            predicted_positive = normalize_risk_score(report.risk_score) >= threshold
            actual_positive = bool(
                (float(rec.attendance_percentage or 0) < 60.0)
                or (float(rec.cgpa or 0) < 5.0)
                or (int(rec.backlogs_current or 0) >= 4)
                or bool(rec.fee_dues)
            )
            if predicted_positive and actual_positive:
                confusion_matrix['TP'] += 1
                if report.student.branch in branch_stats:
                    branch_stats[report.student.branch]['tp'] += 1
            elif predicted_positive and not actual_positive:
                confusion_matrix['FP'] += 1
                if report.student.branch in branch_stats:
                    branch_stats[report.student.branch]['fp'] += 1
            elif not predicted_positive and actual_positive:
                confusion_matrix['FN'] += 1
                if report.student.branch in branch_stats:
                    branch_stats[report.student.branch]['fn'] += 1
            else:
                confusion_matrix['TN'] += 1

    overall_precision = 0.0
    overall_recall = 0.0
    tp = confusion_matrix['TP']
    fp = confusion_matrix['FP']
    fn = confusion_matrix['FN']
    if (tp + fp) > 0:
        overall_precision = tp / (tp + fp)
    if (tp + fn) > 0:
        overall_recall = tp / (tp + fn)

    precision_recall_by_branch = []
    for code, _display in BRANCH_CHOICES:
        b = branch_stats[code]
        b_tp = b['tp']
        b_fp = b['fp']
        b_fn = b['fn']
        precision = (b_tp / (b_tp + b_fp)) if (b_tp + b_fp) else 0.0
        recall = (b_tp / (b_tp + b_fn)) if (b_tp + b_fn) else 0.0
        precision_recall_by_branch.append({
            'branch': b['branch'],
            'precision': round(precision * 100, 1),
            'recall': round(recall * 100, 1),
            'support': b_tp + b_fn,
        })

    # Filter option lists
    batch_years = list(
        StudentProfile.objects.values_list('batch_year', flat=True).distinct().order_by('batch_year')
    )
    semesters = list(
        AcademicRecord.objects.values_list('semester', flat=True).distinct().order_by('semester')
    )
    context = {
        'filters': filters,
        'batch_years': batch_years,
        'semesters': semesters,
        'branch_choices': BRANCH_CHOICES,
        'row_count': int(df.shape[0]) if df is not None else 0,
        'stats': _summary_stats(df),
        'kpis': kpis,
        'risk_counts': risk_counts,
        'trend': trend,
        'branch_high': branch_high,
        'cohort_by_batch': cohort_by_batch,
        'heatmap': heatmap,
        'intervention_outcomes': intervention_outcomes,
        'drift_labels': drift_labels,
        'drift_data': drift_data,
        'spikes_by_branch': spikes_by_branch,
        'spikes_by_branch_display': spikes_by_branch_display,
        'spikes_has_activity': spikes_has_activity,
        'retraining_runs': retraining_runs,
        'model_version': model_version,
        'threshold_pct': threshold_pct,
        'outcome_label_count': outcome_qs.count(),
        'outcome_proxy_used': outcome_proxy_used,
        'confusion_matrix': confusion_matrix,
        'overall_precision': round(overall_precision * 100, 1),
        'overall_recall': round(overall_recall * 100, 1),
        'precision_recall_by_branch': precision_recall_by_branch,
        'generated_at': now(),
    }
    return render(request, 'academics/data_explorer.html', context)


@login_required
def data_explorer_api(request):
    from accounts.decorators import allowed_users
    return allowed_users(allowed_roles=['ADMIN', 'FACULTY', 'COUNSELOR'])(_data_explorer_api_impl)(request)


def _data_explorer_api_impl(request):
    filters = _get_filters_from_request(request)
    df = _df_from_records(filters)
    payload = {
        'filters': filters,
        'row_count': int(df.shape[0]) if df is not None else 0,
        'stats': _summary_stats(df),
        'risk_counts': (df['risk_level'].fillna('UNKNOWN').value_counts().to_dict() if not df.empty else {}),
    }
    return JsonResponse(payload)


@login_required
def export_records_csv(request):
    from accounts.decorators import allowed_users
    return allowed_users(allowed_roles=['ADMIN', 'FACULTY', 'COUNSELOR'])(_export_records_csv_impl)(request)


def _export_records_csv_impl(request):
    filters = _get_filters_from_request(request)
    df = _df_from_records(filters)
    csv_bytes = df.to_csv(index=False).encode('utf-8')
    filename = f"student_records_{now().strftime('%Y%m%d_%H%M%S')}.csv"
    resp = HttpResponse(csv_bytes, content_type='text/csv; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    return resp


@login_required
def export_records_excel(request):
    from accounts.decorators import allowed_users
    return allowed_users(allowed_roles=['ADMIN', 'FACULTY', 'COUNSELOR'])(_export_records_excel_impl)(request)


def _export_records_excel_impl(request):
    filters = _get_filters_from_request(request)
    df = _df_from_records(filters)
    filename = f"student_records_{now().strftime('%Y%m%d_%H%M%S')}.xlsx"

    # Pandas requires openpyxl for .xlsx
    from io import BytesIO
    bio = BytesIO()
    with pd.ExcelWriter(bio, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='Records')
    bio.seek(0)

    resp = HttpResponse(
        bio.read(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    return resp