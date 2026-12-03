"""WSGI 入口，供 Waitress 加载：cpms.wsgi:application"""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cpms.settings")

application = get_wsgi_application()
