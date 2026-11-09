#!/usr/bin/env python3
"""Web management. Use config.preview_settings explicitly for the synthetic UI demo."""
import os
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
from django.core.management import execute_from_command_line

execute_from_command_line(sys.argv)
