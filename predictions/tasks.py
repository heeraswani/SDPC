import os
import subprocess
import sys

from celery import shared_task
from django.conf import settings


@shared_task
def schedule_model_retraining():
    manage_py = os.path.join(settings.BASE_DIR, 'manage.py')
    result = subprocess.run(
        [sys.executable, manage_py, 'retrain_model'],
        cwd=settings.BASE_DIR,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or 'Model retraining failed')
    return result.stdout.strip() or 'Model retraining completed'
