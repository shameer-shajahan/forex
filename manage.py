#!/usr/bin/env python3
"""Run Django's manage.py from the project root.

The Django project lives in backend/. This file lets you run any management
command from the project folder instead:

    python3 manage.py runserver 1200
    python3 manage.py migrate
    python3 manage.py test

It does three things, then hands over to Django:

1. Switches to the project's virtualenv. If Python is not already running
   inside it, the command restarts with the virtualenv's Python, so the
   pinned packages in backend/requirements.txt are used rather than whatever
   is installed globally. The virtualenv is looked for in the same places as
   the .env file: backend/.venv, then .venv in this folder, then .venv one
   level above it (outside the repository).
2. Changes the working directory to backend/, so test discovery and any
   relative paths behave exactly as they do when you run backend/manage.py.
3. Puts backend/ on the import path, so config.settings can be found.
"""

import os
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = PROJECT_DIR / "backend"

VENV_CANDIDATES = [
    BACKEND_DIR / ".venv",         # forex/backend/.venv
    PROJECT_DIR / ".venv",         # forex/.venv (project folder)
    PROJECT_DIR.parent / ".venv",  # ../.venv (outside the project folder)
]


def use_project_venv():
    """Restart under the project's virtualenv if we are not already in it."""
    venv = next((path for path in VENV_CANDIDATES if (path / "bin" / "python").exists()), None)
    if venv is None:
        return  # No virtualenv found: carry on with the current Python.
    if Path(sys.prefix).resolve() == venv.resolve():
        return  # Already running inside it.
    venv_python = str(venv / "bin" / "python")
    os.execv(venv_python, [venv_python, str(Path(__file__).resolve()), *sys.argv[1:]])


def main():
    use_project_venv()

    # An absolute argv[0] lets runserver's auto-reloader restart this file
    # correctly after the chdir below.
    sys.argv[0] = str(Path(__file__).resolve())
    os.chdir(BACKEND_DIR)
    sys.path.insert(0, str(BACKEND_DIR))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Create the virtualenv and install the "
            "requirements (see README.md, 'Run it locally')."
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
