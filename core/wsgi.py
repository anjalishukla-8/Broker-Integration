"""
WSGI config for core project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/4.2/howto/deployment/wsgi/
"""

import os
from dotenv import load_dotenv
from django.conf import settings
from datetime import datetime

from django.core.wsgi import get_wsgi_application

# os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')
load_dotenv()

log_base_dir = os.path.join(settings.BASE_DIR, "CommonBrokerLogs")
today_log_dir = os.path.join(log_base_dir, datetime.now().strftime('%d%m%Y'))
os.makedirs(today_log_dir, exist_ok=True)

application = get_wsgi_application()
