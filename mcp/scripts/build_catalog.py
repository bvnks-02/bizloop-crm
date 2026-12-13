"""Build mcp/src/bizloop_mcp/catalog.json from the Django backend.

Run with the backend's interpreter from backend/ (see build-catalog.sh). The catalog is what the MCP server
knows about the API: resources, their fields (from drf-spectacular), filters, search/ordering and custom actions
(from the registered viewsets). Production serves /api/schema/ to admins only, so the MCP cannot fetch it.
"""
import json
import os
import sys

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'simplecrm.settings')
os.environ.setdefault('DJANGO_DEBUG', '1')
sys.path.insert(0, os.getcwd())

import django  # noqa: E402

django.setup()

from drf_spectacular.generators import SchemaGenerator  # noqa: E402

from simplecrm.urls import router  # noqa: E402

# Query parameters read by hand in get_queryset (not visible to django-filter).
EXTRA_FILTERS = {
    'tasks': {'mine': '1 = only tasks assigned to me', 'overdue': '1 = only overdue tasks'},
    'invoices': {'overdue': '1 = only issued invoices past their due date'},
}

# Custom actions whose request body the generated schema gets wrong or leaves out.
ACTION_HINTS = {
    ('leads', 'convert'): 'Body: fields of the account/contact/deal to create (all optional; defaults come from the '
                          'lead). Creates account + contact + deal and marks the lead CONVERTED.',
    ('deals', 'move'): 'Body: {stage, position?, lost_reason?}. Moving to WON creates the project; LOST needs '
                       'lost_reason.',
    ('deals', 'pipeline'): 'Count and value per stage. Accepts the same filters as the deals list.',
    ('quotes', 'to-invoice'): 'No body. Only a SENT or ACCEPTED quote; returns the new draft invoice.',
    ('invoices', 'issue'): 'No body. Only a DRAFT with at least one line and a total above zero; assigns the number.',
    ('invoices', 'void'): 'Body: {reason} (required). Drafts are deleted instead.',
    ('payments', 'void'): 'Body: {reason} (required). Reverses the linked income transaction.',
    ('credit-notes', 'issue'): 'No body. Issues a draft credit note.',
    ('tasks', 'board'): 'Tasks grouped by status (max 200 per column). Accepts the same filters as the tasks list.',
    ('tasks', 'comments'): 'GET lists the comments; POST body: {body}. Notifies the assignee and reviewer.',
    ('projects', 'economics'): 'Revenue, costs and margin of the project. Finance roles only.',
    ('finance/transactions', 'void'): 'Body: {reason} (required). Payment and commission transactions are voided '
                                      'from their own record instead.',
    ('finance/transactions', 'transfer'): 'Body: {from_account, to_account, amount, date (YYYY-MM-DD), '
                                          'description?}. Creates the two linked transactions.',
    ('finance/recurring', 'run'): 'No body. Creates the proposals for recurring expenses that fell due.',
    ('finance/recurring-proposals', 'confirm'): 'Body: {amount?, date?, money_account?}. Records the expense.',
    ('finance/recurring-proposals', 'skip'): 'Body: {reason} (required).',
    ('finance/budgets', 'status'): 'Spent vs budget per category for the current period.',
    ('finance/commissions', 'approve'): 'No body. Only a PENDING commission; CEO only.',
    ('finance/commissions', 'cancel'): 'Body: {reason} (required).',
    ('finance/commissions', 'pay'): 'Body: {money_account (id), amount?}. Marks paid and creates the expense.',
    ('finance/commissions', 'reverse'): 'Body: {payout (id), reason}. CEO only.',
    ('notifications', 'unread'): 'Unread count and latest unread notifications.',
    ('notifications', 'read-all'): 'No body. Marks all of my notifications read.',
    ('users', 'mini'): 'id, name and role of every active user: use it to find assignee/owner ids.',
}

# Actions that return a file, not JSON: served by the download tool.
FILE_ACTIONS = {'pdf', 'receipt', 'export', 'export-xlsx'}
# Endpoints the MCP never exposes as actions: multipart uploads.
SKIP_ACTIONS = {'import'}


def compact_field(name, spec, required, components):
    """One field as a short dict: type, enum, flags and description."""
    out = {}
    ref = spec.get('$ref') or (spec.get('allOf') or [{}])[0].get('$ref')
    if ref:
        target = components[ref.rsplit('/', 1)[-1]]
        if 'enum' in target:
            out['type'] = 'enum'
            out['enum'] = [v for v in target['enum'] if v not in ('', None)]
        else:
            out['type'] = 'object'
    else:
        t = spec.get('type', 'any')
        if t == 'array':
            item = spec.get('items', {})
            iref = item.get('$ref')
            if iref:
                sub = components[iref.rsplit('/', 1)[-1]]
                out['type'] = 'array'
                out['items'] = {k: compact_field(k, v, k in sub.get('required', []), components)
                                for k, v in sub.get('properties', {}).items() if not v.get('readOnly')}
            else:
                out['type'] = f"array<{item.get('type', 'any')}>"
        else:
            out['type'] = t + (f"({spec['format']})" if spec.get('format') else '')
        if 'enum' in spec:
            out['enum'] = [v for v in spec['enum'] if v not in ('', None)]
    if spec.get('readOnly'):
        out['read_only'] = True
    elif required:
        out['required'] = True
    if spec.get('nullable'):
        out['nullable'] = True
    if spec.get('maxLength'):
        out['max_length'] = spec['maxLength']
    if spec.get('description'):
        out['description'] = spec['description']
    return out


def body_schema(op, components):
    content = (op or {}).get('requestBody', {}).get('content', {})
    ref = content.get('application/json', {}).get('schema', {}).get('$ref')
    return components[ref.rsplit('/', 1)[-1]] if ref else None


def filters_of(viewset):
    fields = getattr(viewset, 'filterset_fields', None) or {}
    out = []
    if isinstance(fields, dict):
        for f, lookups in fields.items():
            out += [f if lk == 'exact' else f'{f}__{lk}' for lk in lookups]
    else:
        out = list(fields)
    return out


def main():
    schema = SchemaGenerator().get_schema(request=None, public=True)
    paths, components = schema['paths'], schema['components']['schemas']
    resources = {}
    for prefix, viewset, _basename in router.registry:
        base = f'/api/{prefix}/'
        detail = f'/api/{prefix}/{{id}}/'
        ops = {
            'list': 'get' in paths.get(base, {}),
            'create': 'post' in paths.get(base, {}),
            'retrieve': 'get' in paths.get(detail, {}),
            'update': 'patch' in paths.get(detail, {}),
            'delete': 'delete' in paths.get(detail, {}),
        }
        src = body_schema(paths.get(base, {}).get('post') or paths.get(detail, {}).get('patch'), components)
        if src is None:  # read-only resource: describe what it returns
            resp = (paths.get(detail, {}).get('get') or {}).get('responses', {}).get('200', {})
            ref = resp.get('content', {}).get('application/json', {}).get('schema', {}).get('$ref')
            src = components[ref.rsplit('/', 1)[-1]] if ref else {'properties': {}}
        fields = {k: compact_field(k, v, k in src.get('required', []), components)
                  for k, v in src.get('properties', {}).items()}
        actions = {}
        for act in viewset.get_extra_actions():
            path = act.url_path
            if path in SKIP_ACTIONS:
                continue
            entry = {'detail': act.detail, 'methods': sorted(m.upper() for m in act.mapping)}
            if path in FILE_ACTIONS:
                entry['file'] = True
            doc = (ACTION_HINTS.get((prefix, path)) or (act.__doc__ or '').strip().split('\n')[0]).strip()
            if doc:
                entry['description'] = doc
            actions[path] = entry
        if f'/api/{prefix}/export/' in paths:
            actions['export'] = {'detail': False, 'methods': ['GET'], 'file': True,
                                 'description': 'CSV of the list. Accepts the list filters.'}
        doc = (viewset.__doc__ or '').strip().split('\n')[0]
        resources[prefix] = {
            'description': '' if doc.startswith('ViewSet mixin') else doc,
            'operations': [k for k, v in ops.items() if v],
            'fields': fields,
            'filters': filters_of(viewset),
            'extra_filters': EXTRA_FILTERS.get(prefix, {}),
            'search': list(getattr(viewset, 'search_fields', []) or []),
            'ordering': list(getattr(viewset, 'ordering_fields', []) or []),
            'actions': actions,
        }
    catalog = {'api_version': schema['info']['version'], 'resources': resources}
    json.dump(catalog, sys.stdout, indent=1, sort_keys=True, ensure_ascii=False)
    sys.stdout.write('\n')


if __name__ == '__main__':
    main()
