# # predictions/views.py
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.shortcuts import get_object_or_404
from django.conf import settings

# Local models
from academics.models import StudentProfile
from .models import PredictionReport

# import pdfkit
from predictions.utils import predict_risk_for_student as predict_risk_for_student_service


def export_student_report(request, student_id):
    """Generate a PDF report for the given student and return as attachment.

    Uses `wkhtmltopdf` via `pdfkit` on Windows for better CSS support. If
    wkhtmltopdf isn't available or fails, falls back to xhtml2pdf to avoid
    breaking the endpoint entirely.
    """
    student = get_object_or_404(StudentProfile, id=student_id)
    records = student.academic_records.all()
    prediction = student.predictions.order_by('-generated_at').first() if hasattr(student, 'predictions') else None

    template_path = 'predictions/report_pdf.html'
    context = {'student': student, 'records': records, 'prediction': prediction}

    html = render_to_string(template_path, context, request=request)

    filename = f'Report_{student.enrollment_number}.pdf'

    # Try wkhtmltopdf via pdfkit (better CSS rendering). If it fails, fallback to xhtml2pdf.
    options = {
        'enable-local-file-access': None,  # allow accessing local static files if needed
    }

    try:
        import pdfkit
        wk_cmd = getattr(settings, 'WKHTMLTOPDF_CMD', None)
        config = pdfkit.configuration(wkhtmltopdf=wk_cmd) if wk_cmd else None
        pdf = pdfkit.from_string(html, False, options=options, configuration=config)
        response = HttpResponse(pdf, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response
    except Exception:
        # Deliberately import here to keep pdfkit the primary dependency optional
        try:
            from xhtml2pdf import pisa
            response = HttpResponse(content_type='application/pdf')
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            pisa.CreatePDF(html, dest=response)
            return response
        except Exception:
            # Final fallback: return simple HTML response indicating failure
            return HttpResponse('Unable to generate PDF at this time.', status=500)


def generate_prediction(request, record_id):
    """Generate a prediction for an AcademicRecord and save a PredictionReport.

    This is a lightweight rule-based fallback used when a ML model isn't
    available; it ensures the URL referenced by templates works.
    """
    from academics.models import AcademicRecord
    from django.shortcuts import redirect
    from predictions.models import PredictionReport

    # Only accept POST requests from the faculty UI
    if request.method != 'POST':
        return redirect('faculty_dashboard')

    record = get_object_or_404(AcademicRecord, id=record_id)
    student = record.student
    predict_risk_for_student_service(student)
    return redirect('faculty_dashboard')


def _legacy_predict_risk_for_student_rule_based(student):
    """Rule-based fallback prediction using latest AcademicRecord.

    Saves/updates a PredictionReport for the student's latest semester record.
    """
    from academics.models import AcademicRecord
    from predictions.models import PredictionReport

    record = (
        AcademicRecord.objects
        .filter(student=student)
        .order_by('-semester', '-updated_at')
        .first()
    )
    if record is None:
        return None

    attendance = float(record.attendance_percentage or 0.0)
    sgpa = float(record.sgpa or 0.0)
    backlogs = int(record.backlogs_current or 0)

    # Keep as probability-like score in [0, 1]
    score = max(0.0, 1.0 - (sgpa / 10.0)) * 0.6 + min(1.0, backlogs / 5.0) * 0.4

    if sgpa < 5 or backlogs >= 4 or attendance < 50:
        risk_level = 'HIGH'
    elif sgpa < 7 or backlogs >= 2 or attendance < 75:
        risk_level = 'MEDIUM'
    else:
        risk_level = 'LOW'
    PredictionReport.objects.update_or_create(
        academic_record=record,
        defaults={
            'student': student,
            'risk_level': risk_level,
            'risk_score': round(score, 4),
        }
    )
    return risk_level


# predictions/views.py  –  Production Dropout Prediction Views
# ─────────────────────────────────────────────────────────────
# Integrates the trained RandomForest model into your Django app.
# Supports: single student predict, bulk predict-all, and API endpoint.
# ─────────────────────────────────────────────────────────────

import os
import json
import joblib
import numpy as np
import pandas as pd

from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.contrib import messages

# ── Adjust these imports to match your actual models ──────────────────────────
from academics.models import AcademicRecord   # has: attendance, sgpa, cgpa, backlogs, fee_dues, semester
from academics.models import StudentProfile   # your student model

# ─────────────────────────────────────────────────────────────────────────────
# MODEL LOADER  (loaded once at startup – not on every request)
# ─────────────────────────────────────────────────────────────────────────────
_MODEL      = None
_MODEL_META = None

def _get_model():
    """Lazy-load the model once and cache it in memory."""
    global _MODEL, _MODEL_META
    if _MODEL is None:
        model_path = os.path.join(
            os.path.dirname(__file__), 'ml_models', 'dropout_model.pkl'
        )
        meta_path = os.path.join(
            os.path.dirname(__file__), 'ml_models', 'model_meta.json'
        )
        if not os.path.exists(model_path):
            raise FileNotFoundError(
                f"Model not found at {model_path}. "
                "Run train_model.py first."
            )
        _MODEL      = joblib.load(model_path)
        with open(meta_path) as f:
            _MODEL_META = json.load(f)
    return _MODEL, _MODEL_META


# ─────────────────────────────────────────────────────────────────────────────
# CORE PREDICTION HELPER
# ─────────────────────────────────────────────────────────────────────────────
RISK_LABELS  = {'0': 'Low', '1': 'Medium', '2': 'High'}
RISK_COLORS  = {'Low': 'success', 'Medium': 'warning', 'High': 'danger'}
RISK_ACTIONS = {
    'Low':    "Student is on track. Continue monitoring.",
    'Medium': "Counselling session recommended. Review attendance and grades.",
    'High':   "Immediate intervention required. Contact student and guardian.",
}

def predict_for_record(record):
    """
    Given a single AcademicRecord ORM object, return a dict with:
      risk_level  (0 / 1 / 2)
      risk_label  ('Low' / 'Medium' / 'High')
      risk_color  (Bootstrap colour class)
      action      (recommended action string)
      probabilities (dict: Low/Medium/High → %)
    """
    model, meta = _get_model()
    features = meta['features']   # ['Attendance %','SGPA','CGPA','Backlogs','Fee Dues','Semester']

    row = {
        'Attendance %': record.attendance,
        'SGPA':         record.sgpa,
        'CGPA':         record.cgpa,
        'Backlogs':     record.backlogs,
        'Fee Dues':     int(record.fee_dues),
        'Semester':     record.semester,
    }
    X = pd.DataFrame([row])[features]

    risk_int   = int(model.predict(X)[0])
    proba      = model.predict_proba(X)[0]
    risk_label = RISK_LABELS[str(risk_int)]

    return {
        'risk_level':     risk_int,
        'risk_label':     risk_label,
        'risk_color':     RISK_COLORS[risk_label],
        'action':         RISK_ACTIONS[risk_label],
        'probabilities':  {
            'Low':    round(proba[0] * 100, 1),
            'Medium': round(proba[1] * 100, 1),
            'High':   round(proba[2] * 100, 1),
        },
    }


# ─────────────────────────────────────────────────────────────────────────────
# VIEW 1 – Predict a single student (latest semester record)
# ─────────────────────────────────────────────────────────────────────────────
@login_required
def predict_student(request, student_id):
    """
    GET  /predictions/student/<student_id>/
    Shows the dropout risk prediction for a student's latest academic record.
    """
    student = get_object_or_404(Student, pk=student_id)

    # Get the most recent record for this student
    record = (
        AcademicRecord.objects
        .filter(student=student)
        .order_by('-semester', '-updated')
        .first()
    )

    if record is None:
        messages.error(request, "No academic records found for this student.")
        return render(request, 'predictions/no_record.html', {'student': student})

    try:
        result = predict_for_record(record)
    except FileNotFoundError as e:
        messages.error(request, str(e))
        return render(request, 'predictions/error.html')

    context = {
        'student':  student,
        'record':   record,
        'result':   result,
    }
    return render(request, 'predictions/student_result.html', context)


# ─────────────────────────────────────────────────────────────────────────────
# VIEW 2 – Predict ALL students (bulk)
# ─────────────────────────────────────────────────────────────────────────────
@login_required
def predict_all_students(request):
    """
    GET  /predictions/all/
    Runs predictions for every student using their latest academic record.
    Stable output: each student always gets the same prediction for the
    same data because the model and feature engineering are deterministic.
    """
    try:
        model, meta = _get_model()
    except FileNotFoundError as e:
        messages.error(request, str(e))
        return render(request, 'predictions/error.html')

    students = Student.objects.all().prefetch_related('academicrecord_set')
    results  = []

    for student in students:
        record = (
            student.academicrecord_set
            .order_by('-semester', '-updated')
            .first()
        )
        if record is None:
            continue

        result = predict_for_record(record)
        results.append({
            'student': student,
            'record':  record,
            **result,
        })

    # Sort: High risk first
    risk_order = {'High': 0, 'Medium': 1, 'Low': 2}
    results.sort(key=lambda r: risk_order[r['risk_label']])

    # Summary counts
    summary = {
        'total':  len(results),
        'high':   sum(1 for r in results if r['risk_label'] == 'High'),
        'medium': sum(1 for r in results if r['risk_label'] == 'Medium'),
        'low':    sum(1 for r in results if r['risk_label'] == 'Low'),
    }

    context = {
        'results': results,
        'summary': summary,
        'model_accuracy': meta.get('test_accuracy', 'N/A'),
    }
    return render(request, 'predictions/all_results.html', context)


# ─────────────────────────────────────────────────────────────────────────────
# VIEW 3 – JSON API endpoint (for AJAX / frontend calls)
# ─────────────────────────────────────────────────────────────────────────────
@login_required
@require_POST
def predict_api(request):
    """
    POST /predictions/api/
    Body (JSON): {"student_id": 123}
    Returns:     {"risk_label": "High", "risk_level": 2, "probabilities": {...}, "action": "..."}
    """
    try:
        body      = json.loads(request.body)
        student_id = body.get('student_id')
        if not student_id:
            return JsonResponse({'error': 'student_id is required'}, status=400)

        student = get_object_or_404(Student, pk=student_id)
        record  = (
            AcademicRecord.objects
            .filter(student=student)
            .order_by('-semester', '-updated')
            .first()
        )
        if record is None:
            return JsonResponse({'error': 'No academic records found'}, status=404)

        result = predict_for_record(record)
        return JsonResponse({
            'student_id':    student_id,
            'student_name':  str(student),
            **result,
        })

    except FileNotFoundError as e:
        return JsonResponse({'error': str(e)}, status=500)
    except Exception as e:
        return JsonResponse({'error': f'Prediction failed: {str(e)}'}, status=500)
