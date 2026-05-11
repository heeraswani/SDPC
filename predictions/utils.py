# predictions/utils.py
import logging
import time

from django.db import OperationalError

from predictions.services.predictor import predict_with_active_model

logger = logging.getLogger(__name__)

def predict_student_risk(academic_record):
    try:
        risk_level, risk_score = predict_with_active_model(academic_record)
        return risk_level, risk_score

    except Exception as exc:
        logger.warning(f"ML model unavailable. Using heuristic fallback. Error: {exc}")
        
        # --- RULE-BASED FALLBACK LOGIC ---
        attendance = academic_record.attendance_percentage
        sgpa = academic_record.sgpa
        backlogs = academic_record.backlogs_current
        
        # Calculate a rough risk percentage
        score = max(0.0, 1.0 - (sgpa / 10.0)) * 0.6 + min(1.0, backlogs / 5.0) * 0.4
        risk_score = round(score * 100.0, 2)
        
        if sgpa < 5.0 or backlogs >= 4 or attendance < 50.0:
            risk_level = 'HIGH'
        elif sgpa < 7.0 or backlogs >= 2 or attendance < 75.0:
            risk_level = 'MEDIUM'
        else:
            risk_level = 'LOW'
            
        return risk_level, risk_score

def predict_risk_for_student(student):
    """Predict and save risk using the latest academic record."""
    from predictions.models import PredictionReport
    prefetched = getattr(student, '_prefetched_objects_cache', {}).get('academic_records')
    if prefetched is not None:
        if not prefetched:
            return None
        latest_record = max(
            prefetched,
            key=lambda r: (int(r.semester or 0), r.updated_at or r.created_at),
        )
    else:
        latest_record = student.academic_records.order_by('-semester', '-updated_at', '-created_at').first()
        if latest_record is None:
            return None
    risk_level, risk_score = predict_student_risk(latest_record)
    # Save/update with retries for transient SQLite write locks.
    defaults = {
        'student': student,
        'risk_level': risk_level,
        'risk_score': round(risk_score, 2),
    }
    retry_delays = (0.05, 0.1, 0.2, 0.4)
    for attempt, delay in enumerate(retry_delays, start=1):
        try:
            PredictionReport.objects.update_or_create(
                academic_record=latest_record,
                defaults=defaults,
            )
            break
        except OperationalError as exc:
            message = str(exc).lower()
            is_locked = 'database is locked' in message or 'database table is locked' in message
            if (not is_locked) or attempt == len(retry_delays):
                raise
            time.sleep(delay)
    return risk_level