import os

import joblib
import numpy as np
import pandas as pd
from django.conf import settings


FEATURES = ["Attendance %", "SGPA", "CGPA", "Backlogs", "Fee Dues", "Semester"]
LABEL_MAP = {0: "LOW", 1: "MEDIUM", 2: "HIGH"}
_MODEL = None


def _build_feature_vector(academic_record):
    return pd.DataFrame(
        [[
            float(academic_record.attendance_percentage or 0.0),
            float(academic_record.sgpa or 0.0),
            float(academic_record.cgpa or 0.0),
            int(academic_record.backlogs_current or 0),
            int(bool(academic_record.fee_dues)),
            int(academic_record.semester or 1),
        ]],
        columns=FEATURES,
    )


def predict_with_active_model(academic_record):
    global _MODEL
    model_path = os.path.join(settings.BASE_DIR, "predictions", "ml_models", "dropout_model.pkl")
    if _MODEL is None:
        _MODEL = joblib.load(model_path)
    model = _MODEL
    features = _build_feature_vector(academic_record)

    pred_class = int(model.predict(features)[0])
    probabilities = model.predict_proba(features)[0] if hasattr(model, "predict_proba") else None

    if probabilities is not None:
        risk_score = float(np.max(probabilities)) * 100.0
    else:
        # fallback for models without predict_proba
        risk_score = float((pred_class + 1) / 3.0) * 100.0

    risk_level = LABEL_MAP.get(pred_class, "MEDIUM")
    return risk_level, round(risk_score, 2)
