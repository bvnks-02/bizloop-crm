"""CSV export and import for list endpoints."""

import csv
import io

from django.db import transaction
from django.http import StreamingHttpResponse
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response


MAX_IMPORT_ROWS = 5000


class _Echo:
    def write(self, value):
        return value


def _cell(v):
    if v is None:
        return ''
    s = str(v)
    # Neutralise spreadsheet formula injection.
    if s and s[0] in '=+-@\t\r':
        s = "'" + s
    return s


class CSVExportMixin:
    csv_fields = []

    def get_csv_fields(self):
        """Columns for the current user; override to hide restricted columns (export bypasses serializers)."""
        return self.csv_fields

    @action(detail=False, methods=['get'], url_path='export')
    def export_csv(self, request):
        qs = self.filter_queryset(self.get_queryset())
        fields = self.get_csv_fields()
        writer = csv.writer(_Echo())

        def rows():
            yield '﻿' + writer.writerow(fields)
            for obj in qs.iterator(chunk_size=500):
                yield writer.writerow([_cell(getattr(obj, f'{f}_id', None) if hasattr(obj, f'{f}_id')
                                             else getattr(obj, f, '')) for f in fields])

        name = self.basename or 'export'
        resp = StreamingHttpResponse(rows(), content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = f'attachment; filename="{name}.csv"'
        return resp


class CSVImportMixin:
    """All-or-nothing CSV import. Each row goes through perform_create, so role, branch and audit rules apply."""

    @action(detail=False, methods=['post'], url_path='import', parser_classes=[MultiPartParser])
    def import_csv(self, request):
        """Validate every row first; save all rows or none."""
        upload = request.FILES.get('file')
        if not upload:
            return Response({'detail': 'Attach a CSV file as "file".'}, status=400)
        try:
            text = upload.read().decode('utf-8-sig')
        except UnicodeDecodeError:
            return Response({'detail': 'The file must be UTF-8 encoded CSV.'}, status=400)
        reader = csv.DictReader(io.StringIO(text))
        rows = []
        for i, row in enumerate(reader, start=2):
            if i - 1 > MAX_IMPORT_ROWS:
                return Response({'detail': f'At most {MAX_IMPORT_ROWS} rows per import.'}, status=400)
            clean = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k and k.strip() != 'id'}
            clean = {k: v for k, v in clean.items() if v not in ('', None)}
            rows.append((i, clean))
        errors, serializers_ = [], []
        for line, data in rows:
            s = self.get_serializer(data=data)
            if s.is_valid():
                serializers_.append(s)
            else:
                errors.append({'line': line, 'errors': s.errors})
        if errors:
            return Response({'created': 0, 'errors': errors[:50]}, status=400)
        with transaction.atomic():
            for s in serializers_:
                self.perform_create(s)
        return Response({'created': len(serializers_), 'errors': []}, status=201)
