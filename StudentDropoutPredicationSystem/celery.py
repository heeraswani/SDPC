import os

from celery import Celery


os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'StudentDropoutPredicationSystem.settings')

app = Celery('StudentDropoutPredicationSystem')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()
