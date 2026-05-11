import pandas as pd
import joblib
import json
import os
import warnings
warnings.filterwarnings('ignore')

import django
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'StudentDropoutPredicationSystem.settings')
django.setup()

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from academics.models import AcademicRecord
from predictions.services.trainer import train_and_select_best_model

# ── CONFIG ────────────────────────────────────────────────────────────────────

MODEL_OUT   = os.path.join('predictions', 'ml_models', 'dropout_model.pkl')
META_OUT    = os.path.join('predictions', 'ml_models', 'model_meta.json')
FEATURES    = ['Attendance %', 'SGPA', 'CGPA', 'Backlogs', 'Fee Dues', 'Semester']
LABEL_MAP   = {0: 'Low', 1: 'Medium', 2: 'High'}


# ── 1. LOAD DATA FROM DATABASE ───────────────────────────────────────────────
print("=" * 60)
print("  Student Dropout Risk – Multi-Model Trainer (DB)")
print("=" * 60)

qs = AcademicRecord.objects.select_related('student', 'student__user').all()
data = []
for rec in qs:
    data.append({
        'Student': rec.student.enrollment_number,
        'Branch': rec.student.branch,
        'Attendance %': rec.attendance_percentage,
        'SGPA': rec.sgpa,
        'CGPA': rec.cgpa,
        'Backlogs': rec.backlogs_current,
        'Fee Dues': int(rec.fee_dues),
        'Semester': rec.semester,
    })
df = pd.DataFrame(data)
print(f"\n[OK] Loaded {df.shape[0]} records | {df['Student'].nunique()} unique students")

# ── 2. ENGINEER RISK LABEL ────────────────────────────────────────────────────
def compute_risk(row):
    """
    Rule-based risk scoring:
      Attendance < 60%  → +2 pts  |  < 75%  → +1 pt
      CGPA < 5.0        → +2 pts  |  < 6.5  → +1 pt
      Backlogs ≥ 4      → +2 pts  |  ≥ 2    → +1 pt
      Fee Dues = True   → +1 pt
      ─────────────────────────────────────────────
      Total ≥ 5 → High (2)   |  ≥ 2 → Medium (1)  |  else → Low (0)
    """
    score = 0
    if row['Attendance %'] < 60:   score += 2
    elif row['Attendance %'] < 75: score += 1
    if row['CGPA'] < 5.0:          score += 2
    elif row['CGPA'] < 6.5:        score += 1
    if row['Backlogs'] >= 4:       score += 2
    elif row['Backlogs'] >= 2:     score += 1
    if row['Fee Dues']:             score += 1
    if score >= 5:   return 2
    elif score >= 2: return 1
    return 0

df['risk_level'] = df.apply(compute_risk, axis=1)
print("\n[INFO] Risk Level Distribution:")
for k, v in df['risk_level'].value_counts().sort_index().items():
    print(f"   {LABEL_MAP[k]:<8} ({k}): {v:>5}  ({v/len(df)*100:.1f}%)")

# ── 3. PREPARE FEATURES ───────────────────────────────────────────────────────
df['Fee Dues'] = df['Fee Dues'].astype(int)
X = df[FEATURES]
y = df['risk_level']

# ── 4. TRAIN MULTIPLE MODELS + SELECT BEST ───────────────────────────────────
best_name, model_version, best_model, metrics = train_and_select_best_model(X, y, branch_groups=df['Branch'])
print(f"\n[BEST] Best model selected: {best_name}")
for name, stat in metrics.items():
    print(
        f"   {name:<20} | CV F1: {stat['cv_f1_weighted']:>6.2f}% | "
        f"Test F1: {stat['test_f1_weighted']:>6.2f}% | "
        f"High Recall: {stat['test_high_recall']:>6.2f}%"
    )

# ── 5. SAVE MODEL + META ──────────────────────────────────────────────────────
os.makedirs(os.path.dirname(MODEL_OUT), exist_ok=True)
joblib.dump(best_model, MODEL_OUT)

meta = {
    'model_name': best_name,
    'model_version': model_version,
    'features': FEATURES,
    'label_map': {str(k): v for k, v in LABEL_MAP.items()},
    'candidate_metrics': metrics,
}
with open(META_OUT, 'w', encoding='utf-8') as f:
    json.dump(meta, f, indent=2)

print(f"\n[SAVED] Model saved -> {MODEL_OUT}")
print(f"[SAVED] Meta  saved -> {META_OUT}")
print("\n" + "=" * 60)
