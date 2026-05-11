# accounts/views.py
from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.management import call_command
from django.db.models import Avg, Count, Q, OuterRef, Subquery
from academics.models import StudentProfile, BRANCH_CHOICES
from predictions.models import PredictionReport
from academics.models import AcademicRecord
from counseling.models import CounselingSession
from django.contrib.auth import get_user_model
from .decorators import allowed_users
from academics.models import FacultyAssignment
from academics.models import FacultyProfile
from django.views.decorators.http import require_POST

# Use get_user_model to avoid circular imports and respect AUTH_USER_MODEL
User = get_user_model()

def login_view(request):
    # If user is already logged in, send them to their dashboard
    if request.user.is_authenticated:
        return redirect_based_on_role(request.user)

    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            return redirect_based_on_role(user)
    else:
        form = AuthenticationForm()
        
    return render(request, 'accounts/login.html', {'form': form})

def logout_view(request):
    logout(request)
    return redirect('login')

# Helper function to check role and redirect
def redirect_based_on_role(user):
    if user.is_superuser or user.role == 'ADMIN':
        return redirect('admin_dashboard')
    elif user.role == 'FACULTY':
        return redirect('faculty_dashboard')
    elif user.role == 'COUNSELOR':
        return redirect('counselor_dashboard')
    elif user.role == 'STUDENT':
        return redirect('student_dashboard')
    return redirect('login')

# --- DASHBOARD VIEWS ---
@login_required
def admin_dashboard(request):
    if not request.user.is_superuser and request.user.role != 'ADMIN':
        return redirect('login')

    # 1. User Counts
    total_students = StudentProfile.objects.count()
    total_academic_records = AcademicRecord.objects.count()
    total_faculty = User.objects.filter(role='FACULTY').count()
    total_counselors = User.objects.filter(role='COUNSELOR').count()

    # Student totals by branch
    branch_totals_qs = StudentProfile.objects.values('branch').annotate(total=Count('id'))
    branch_totals = {entry['branch']: entry['total'] for entry in branch_totals_qs}
    branch_counts = [
        {'branch': display, 'total': branch_totals.get(code, 0)}
        for code, display in BRANCH_CHOICES
    ]

    # Counselor totals by branch
    counselor_totals_qs = User.objects.filter(role='COUNSELOR').values('branch').annotate(total=Count('id'))
    counselor_totals = {entry['branch']: entry['total'] for entry in counselor_totals_qs}
    counselor_branch_counts = [
        {'branch': display, 'total': counselor_totals.get(code, 0)}
        for code, display in BRANCH_CHOICES
    ]

    # 2. Risk Distribution for Chart.js
    # Count the latest prediction per student so the chart reflects current risk status,
    # not every historical report entry.
    latest_report = PredictionReport.objects.filter(student=OuterRef('student')).order_by('-generated_at')
    latest_predictions = PredictionReport.objects.filter(pk=Subquery(latest_report.values('pk')[:1]))
    risk_counts = latest_predictions.values('risk_level').annotate(total=Count('risk_level'))

    # Format data for the chart [Low, Medium, High]
    chart_data = [0, 0, 0]  # Default
    for entry in risk_counts:
        if entry['risk_level'] == 'LOW': chart_data[0] = entry['total']
        elif entry['risk_level'] == 'MEDIUM': chart_data[1] = entry['total']
        elif entry['risk_level'] == 'HIGH': chart_data[2] = entry['total']

    # 3. High-risk by branch (latest prediction per student)
    by_branch_qs = (
        latest_predictions
        .values('student__branch', 'risk_level')
        .annotate(total=Count('id'))
    )
    by_branch = {(e['student__branch'], e['risk_level']): e['total'] for e in by_branch_qs}
    risk_branch_labels = [display for code, display in BRANCH_CHOICES]
    risk_branch_data = {
        'LOW': [int(by_branch.get((code, 'LOW'), 0)) for code, _ in BRANCH_CHOICES],
        'MEDIUM': [int(by_branch.get((code, 'MEDIUM'), 0)) for code, _ in BRANCH_CHOICES],
        'HIGH': [int(by_branch.get((code, 'HIGH'), 0)) for code, _ in BRANCH_CHOICES],
    }

    context = {
        'total_students': total_students,
        'total_academic_records': total_academic_records,
        'total_faculty': total_faculty,
        'total_counselors': total_counselors,
        'chart_data': chart_data,
        'risk_branch_labels': risk_branch_labels,
        'risk_branch_data': risk_branch_data,
        'branch_counts': branch_counts,
        'counselor_branch_counts': counselor_branch_counts,
    }
    return render(request, 'dashboards/admin_dashboard.html', context)


@login_required
@require_POST
def retrain_model_now(request):
    if not request.user.is_superuser and request.user.role != 'ADMIN':
        return redirect('login')

    try:
        from predictions.tasks import schedule_model_retraining
        schedule_model_retraining.delay()
        messages.success(request, 'Model retraining has been queued in the background.')
    except Exception:
        # Fallback when Celery/worker is not available in local setup.
        try:
            call_command('retrain_model')
            messages.success(request, 'Model retraining completed successfully.')
        except Exception as exc:
            messages.error(request, f'Model retraining failed: {exc}')

    return redirect('admin_dashboard')

# accounts/views.py (Inside faculty_dashboard)
@login_required
@allowed_users(allowed_roles=['FACULTY'])
def faculty_dashboard(request):
    query = (request.GET.get('q') or '').strip()
    risk_filter = (request.GET.get('risk') or 'ALL').strip().upper()
    try:
        faculty_profile = FacultyProfile.objects.get(user=request.user)
    except FacultyProfile.DoesNotExist:
        return render(
            request,
            'dashboards/faculty_dashboard.html',
            {'students': [], 'query': query, 'risk_filter': risk_filter, 'error': 'No branch assigned.'},
        )

    # Get all assignments for this faculty
    assignments = FacultyAssignment.objects.filter(faculty=faculty_profile)
    # Build a filter for (branch, semester) pairs
    filters = [
        {'branch': a.branch, 'semester': a.semester} for a in assignments
    ]
    # Get all students in the assigned branch/semester(s)
    students = StudentProfile.objects.none()
    for f in filters:
        # Find students in branch and with at least one academic record in the semester
        student_ids = AcademicRecord.objects.filter(semester=f['semester'], student__branch=f['branch']).values_list('student_id', flat=True)
        students = students | StudentProfile.objects.filter(id__in=student_ids)
    students = students.distinct().select_related('user').prefetch_related('academic_records__predictionreport')
    latest_report = (
        PredictionReport.objects
        .filter(student=OuterRef('pk'))
        .order_by('-generated_at')
    )
    students = students.annotate(
        latest_risk_level=Subquery(latest_report.values('risk_level')[:1]),
        latest_risk_score=Subquery(latest_report.values('risk_score')[:1]),
    )

    roster_counts = {
        'total': students.count(),
        'high': students.filter(latest_risk_level='HIGH').count(),
        'medium': students.filter(latest_risk_level='MEDIUM').count(),
        'low': students.filter(latest_risk_level='LOW').count(),
        'unpredicted': students.filter(latest_risk_level__isnull=True).count(),
    }

    if query:
        students = students.filter(
            Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(user__username__icontains=query)
            | Q(enrollment_number__icontains=query)
        )
    if risk_filter in ('HIGH', 'MEDIUM', 'LOW'):
        students = students.filter(latest_risk_level=risk_filter)
    elif risk_filter == 'UNPREDICTED':
        students = students.filter(latest_risk_level__isnull=True)

    students = students.order_by('-latest_risk_score', 'enrollment_number')
    return render(
        request,
        'dashboards/faculty_dashboard.html',
        {
            'students': students,
            'query': query,
            'risk_filter': risk_filter,
            'roster_counts': roster_counts,
        },
    )

@login_required
def counselor_dashboard(request):
    if request.user.role != 'COUNSELOR':
        return redirect('login')
        
    # Fetch prediction reports that are HIGH or MEDIUM risk for the counselor's department, ordered by newest
    # Optimize by select_related to include the linked student user and academic record
    at_risk_reports = PredictionReport.objects.select_related('student__user', 'academic_record').filter(
        risk_level__in=['HIGH', 'MEDIUM'],
        student__branch=request.user.branch
    ).order_by('-generated_at')
    
    return render(request, 'dashboards/counselor_dashboard.html', {'reports': at_risk_reports})

@login_required
def student_dashboard(request):
    if request.user.role != 'STUDENT':
        return redirect('login')
    
    # 1. Get the student's profile
    # We use .get() because each Student user has exactly one StudentProfile
    try:
        student_profile = request.user.studentprofile
    except StudentProfile.DoesNotExist:
        return render(request, 'dashboards/student_dashboard.html', {'error': 'Profile not found.'})

    # 2. Get academic history
    academic_history = AcademicRecord.objects.filter(student=student_profile).order_by('-semester')

    # 3. Get the latest prediction report
    latest_prediction = PredictionReport.objects.filter(student=student_profile).order_by('-generated_at').first()

    # 4. Get counseling notes
    counseling_notes = CounselingSession.objects.filter(student=student_profile).order_by('-session_date')

    stats = academic_history.aggregate(
        avg_sgpa=Avg('sgpa'),
        avg_attendance=Avg('attendance_percentage'),
        avg_cgpa=Avg('cgpa'),
    )
    top_two = list(academic_history[:2])
    sgpa_delta = None
    if len(top_two) >= 2:
        sgpa_delta = round(float(top_two[0].sgpa or 0.0) - float(top_two[1].sgpa or 0.0), 2)

    risk_action = None
    if latest_prediction:
        risk_action_map = {
            'HIGH': 'Immediate faculty and counselor support is recommended this week.',
            'MEDIUM': 'Maintain weekly study tracking and attend one counseling check-in.',
            'LOW': 'Keep current consistency and continue semester-wise monitoring.',
        }
        risk_action = risk_action_map.get(latest_prediction.risk_level, 'Continue regular progress tracking.')

    context = {
        'student': student_profile,
        'records': academic_history,
        'prediction': latest_prediction,
        'sessions': counseling_notes,
        'semester_count': academic_history.count(),
        'avg_sgpa': stats.get('avg_sgpa'),
        'avg_attendance': stats.get('avg_attendance'),
        'avg_cgpa': stats.get('avg_cgpa'),
        'sgpa_delta': sgpa_delta,
        'risk_action': risk_action,
    }
    return render(request, 'dashboards/student_dashboard.html', context)

# Predict all students for faculty
@login_required
@allowed_users(allowed_roles=['FACULTY'])
@require_POST
def predict_all_students_faculty(request):
    try:
        faculty_profile = FacultyProfile.objects.get(user=request.user)
    except FacultyProfile.DoesNotExist:
        return redirect('faculty_dashboard')

    assignments = FacultyAssignment.objects.filter(faculty=faculty_profile)
    filters = [
        {'branch': a.branch, 'semester': a.semester} for a in assignments
    ]
    students = StudentProfile.objects.none()
    for f in filters:
        student_ids = AcademicRecord.objects.filter(semester=f['semester'], student__branch=f['branch']).values_list('student_id', flat=True)
        students = students | StudentProfile.objects.filter(id__in=student_ids)
    students = students.distinct().select_related('user').prefetch_related('academic_records')

    for student in students:
        predict_risk_for_student(student)
    return redirect('faculty_dashboard')