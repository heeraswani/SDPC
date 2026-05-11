import os
import subprocess
import sys
import json

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone


class Command(BaseCommand):
    help = 'Retrain the dropout prediction model by running train_model.py'

    def handle(self, *args, **options):
        from predictions.models import ModelRetrainingRun

        started_at = timezone.now()
        script_path = os.path.join(settings.BASE_DIR, 'train_model.py')
        if not os.path.exists(script_path):
            raise CommandError(f'train_model.py not found at {script_path}')

        self.stdout.write(self.style.NOTICE('Starting model retraining...'))
        process = subprocess.run(
            [sys.executable, script_path],
            cwd=settings.BASE_DIR,
            check=False,
            capture_output=True,
            text=True,
        )
        if process.stdout:
            self.stdout.write(process.stdout)
        if process.returncode != 0:
            ModelRetrainingRun.objects.create(
                triggered_by='management_command',
                model_version='',
                status='FAILED',
                started_at=started_at,
                completed_at=timezone.now(),
                details=process.stderr.strip() or 'Model retraining failed',
            )
            raise CommandError(process.stderr.strip() or 'Model retraining failed')

        model_version = ''
        meta_path = os.path.join(settings.BASE_DIR, 'predictions', 'ml_models', 'model_meta.json')
        if os.path.exists(meta_path):
            try:
                with open(meta_path, 'r', encoding='utf-8') as meta_file:
                    meta = json.load(meta_file)
                model_version = str(meta.get('model_version') or '')
            except Exception:
                model_version = ''

        ModelRetrainingRun.objects.create(
            triggered_by='management_command',
            model_version=model_version,
            status='SUCCESS',
            started_at=started_at,
            completed_at=timezone.now(),
            details='Model retraining completed successfully.',
        )
        self.stdout.write(self.style.SUCCESS('Model retraining completed successfully.'))
