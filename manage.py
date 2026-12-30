#!/usr/bin/env python3
"""Django entry point for the independent LabFlow prototype."""

import os
import sys

from django.core.management import execute_from_command_line

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "django_lims.settings")
    execute_from_command_line(sys.argv)
