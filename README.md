# 📊 Student Dropout Prediction System

[![Django](https://img.shields.io/badge/Django-4.2-green)](https://www.djangoproject.com/) [![scikit-learn](https://img.shields.io/badge/scikit--learn-1.7-blue)](https://scikit-learn.org/) [![Celery](https://img.shields.io/badge/Celery-5.4-red)](https://docs.celeryq.dev/)

A **role-based Django web application** for **student academic tracking**, **AI-powered dropout risk prediction**, and **intervention analytics**. Features bulk data import, interactive dashboards, ML model retraining, PDF reports, and advanced analytics (risk scorecards, watchlists, data explorer).

## ✨ Key Features

### 🔐 **Role-Based Dashboards**
| Role | Access |
|------|--------|
| **ADMIN** | Full access: All analytics, system health, platform stats API |
| **FACULTY** | Student directory, data explorer, branch risk scorecard, dropout watchlist |
| **COUNSELOR** | Same as Faculty + counseling session notes |
| **STUDENT** | Personal dashboard with risk reports |

### 📚 **Academics & Analytics**
- Bulk CSV import/export (students + semester records)
- Data Explorer: Filters (branch/batch/semester/risk), KPIs, trends, CSV/Excel exports
- Branch Risk Scorecard: Risk index, high-risk %, snapshot exports
- Dropout Watchlist: Dynamic thresholds
- At-Risk Insights: Branch summaries, top high-risk students
- Student Directory: Search, pagination, filters

### 🤖 **ML Predictions**
- **Model**: RandomForest/XGBoost (auto-selected best via CV F1 + high-risk recall)
- **Features**: Attendance %, SGPA, CGPA, Backlogs, Fee Dues, Semester
- **Risk Levels**: LOW/MEDIUM/HIGH (probabilistic scores)
- Auto-retraining via Celery (weekly/monthly)
- PDF Reports (wkhtmltopdf or xhtml2pdf fallback)
- Feature contributions stored in DB

### 📝 **Counseling & Admin**
- Session notes management
- Custom django-unfold admin with exports
- System Health dashboard (data counts, DB size, retraining status)

## 🛠 Tech Stack

- **Backend**: Django 4.2 + SQLite
- **Frontend**: Django Templates + Tailwind CSS (CDN) + Chart.js
- **Admin**: django-unfold
- **ML**: scikit-learn, pandas, joblib
- **Tasks**: Celery + Redis
- **Exports**: django-import-export, openpyxl, pdfkit/xhtml2pdf
- **Other**: gender-guesser, reportlab

Full deps: `requirements_new.txt`

## 🚀 Quick Setup (Windows)

1. **Virtual Environment**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install Dependencies**
   ```powershell
   pip install -r requirements_new.txt
   ```

3. **Database & Migrations**
   ```powershell
   python manage.py migrate
   python manage.py createsuperuser
   ```

4. **Generate Demo Data**
   ```powershell
   python manage.py generate_demo_data
   python manage.py generate_highrisk_students
   python manage.py generate_faculty_assignments
   ```

5. **Train ML Model**
   ```powershell
   python train_model.py
   ```

6. **Run Server**
   ```powershell
   python manage.py runserver
   ```
   Open: http://127.0.0.1:8000/accounts/login/

**Optional**: Celery (for retraining): `celery -A StudentDropoutPredicationSystem worker -l info` & `celery -A StudentDropoutPredicationSystem beat -l info`

## 📁 Project Structure

```
StudentDropoutPredictionSystem-main/
├── manage.py
├── requirements_new.txt
├── train_model.py (ML training script)
├── academics/          # Records, bulk import, explorer, analytics
├── accounts/           # Auth, CustomUser, dashboards
├── counseling/         # Session notes
├── predictions/        # ML services, models, tasks, reports
│   └── ml_models/      # dropout_model.pkl + meta.json
├── StudentDropoutPredicationSystem/  # Settings, URLs
├── templates/          # Dashboards, admin, analytics pages
└── db.sqlite3
```

## 🌐 Main URLs

- **Login**: `/accounts/login/`
- **Dashboards**: `/accounts/{role}-dashboard/`
- **Data Explorer**: `/academics/data-explorer/`
- **Bulk Import**: `/academics/bulk-import/`
- **Branch Scorecard**: `/academics/analytics/branch-risk-scorecard/`
- **Watchlist**: `/academics/analytics/dropout-watchlist/`
- **Student Directory**: `/academics/student-directory/`
- **System Health**: `/academics/system-health/`
- **Admin**: `/admin/`

## ⚙️ Management Commands

```bash
# Data Generation
python manage.py generate_demo_data
python manage.py generate_highrisk_students
python manage.py generate_balanced_students
python manage.py generate_faculty_assignments

# ML Operations
python manage.py retrain_model
python train_model.py  # Standalone trainer

# Utilities
python manage.py export_user_credentials
python manage.py infer_gender
python manage.py rebuild_student_ids
```

## 🧪 End-to-End Testing

1. Login as ADMIN → Verify all dashboard quick actions.
2. Bulk Import → Download template → Upload sample CSV (root has examples).
3. Data Explorer → Filter/export CSV/Excel.
4. Analytics → Scorecard/Watchlist → Adjust thresholds/export.
5. Generate Prediction → Faculty action or `/predictions/predict/<record_id>/`.
6. Download PDF → `/predictions/download/<student_id>/`.
7. Admin → Export prediction CSVs.

✅ **Expected**: ~100 demo students, trained model, full analytics populated.

## 🔧 Troubleshooting

- **No ML Model**: Run `python train_model.py`.
- **PDF Fails**: Install wkhtmltopdf or check `WKHTMLTOPDF_CMD` in settings.
- **Celery Errors**: Install Redis, run worker/beat.
- **Static Missing**: CDN-based (needs internet).
- **No Data**: Run demo data commands.

## 🚀 Production Deployment

1. `DEBUG = False`, set `ALLOWED_HOSTS`.
2. PostgreSQL + Gunicorn.
3. wkhtmltopdf system install.
4. Redis + Celery supervisor.
5. `python manage.py collectstatic`.

## 📄 License

MIT License. See original repo for details.

---
