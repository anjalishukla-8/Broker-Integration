from celery import Celery
import os
from dotenv import load_dotenv

from django.conf import settings
from datetime import datetime

# os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings.local')
load_dotenv()

log_base_dir = os.path.join(settings.BASE_DIR, "CommonBrokerLogs")
today_log_dir = os.path.join(log_base_dir, datetime.now().strftime('%d%m%Y'))
os.makedirs(today_log_dir, exist_ok=True)

app = Celery('core')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()
