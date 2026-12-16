"""Build mcp/src/bizloop_mcp/catalog.json, the MCP's offline fallback, from the Django backend.

The live server serves the same description at /api/meta/?include=resources (backend `config/resources.py`), which
the MCP prefers. This bundled copy is only used against a CRM version that predates /api/meta/.
Run with the backend's interpreter from backend/ (see build-catalog.sh).
"""
import json
import os
import sys

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'simplecrm.settings')
os.environ.setdefault('DJANGO_DEBUG', '1')
sys.path.insert(0, os.getcwd())

import django  # noqa: E402

django.setup()

from config.resources import api_version, build_resources  # noqa: E402


def main():
    catalog = {'api_version': api_version(), 'resources': build_resources()}
    json.dump(catalog, sys.stdout, indent=1, sort_keys=True, ensure_ascii=False)
    sys.stdout.write('\n')


if __name__ == '__main__':
    main()
