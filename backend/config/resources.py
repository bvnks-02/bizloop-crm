"""The API description served by /api/meta/?include=resources, for the MCP server (spec 003 §7.2, §7.3).

Built once per worker from drf-spectacular's schema and the registered viewsets, then filtered per user. Action
descriptions and hand-read filters come from `@extend_schema` on the views, so a developer documents an endpoint in
one place. `mcp/scripts/build_catalog.py` uses the same builder for the MCP's offline fallback catalog.
"""
from functools import cache

from django.http import HttpRequest
from rest_framework.request import Request

# Actions that return a file, not JSON: served by the MCP download tool.
FILE_ACTIONS = {'pdf', 'receipt', 'export', 'export-xlsx'}
# Endpoints never exposed as actions: multipart uploads.
SKIP_ACTIONS = {'import'}
# Query parameters every list accepts; not listed as filters.
STANDARD_PARAMS = {'page', 'page_size', 'search', 'ordering'}
# Operation -> (HTTP method, viewset action) used to ask the permission classes.
OPERATIONS = {'list': ('GET', 'list'), 'retrieve': ('GET', 'retrieve'), 'create': ('POST', 'create'),
              'update': ('PATCH', 'partial_update'), 'delete': ('DELETE', 'destroy')}


def _ref_name(ref):
    return ref.rsplit('/', 1)[-1]


def compact_field(spec, required, components):
    """One field as a short dict: type, enum, flags and description."""
    out = {}
    ref = spec.get('$ref') or (spec.get('allOf') or [{}])[0].get('$ref')
    if ref:
        target = components[_ref_name(ref)]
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
                sub = components[_ref_name(iref)]
                out['type'] = 'array'
                out['items'] = {k: compact_field(v, k in sub.get('required', []), components)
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


def _body_schema(op, components):
    content = (op or {}).get('requestBody', {}).get('content', {})
    ref = content.get('application/json', {}).get('schema', {}).get('$ref')
    return components[_ref_name(ref)] if ref else None


def _filters_of(viewset):
    fields = getattr(viewset, 'filterset_fields', None) or {}
    if isinstance(fields, dict):
        return [f if lk == 'exact' else f'{f}__{lk}' for f, lookups in fields.items() for lk in lookups]
    return list(fields)


def _first_line(text):
    return (text or '').strip().split('\n')[0].strip()


def _action_description(paths, prefix, viewset, act):
    """The action's `@extend_schema(description=…)` or docstring. drf-spectacular falls back to the viewset's
    (possibly inherited) class docstring when an action has neither; that text describes the class, so skip it."""
    import inspect
    class_doc = _first_line(inspect.getdoc(viewset))
    path = f'/api/{prefix}/{{id}}/{act.url_path}/' if act.detail else f'/api/{prefix}/{act.url_path}/'
    ops = paths.get(path, {})
    for method in sorted(act.mapping):
        desc = _first_line(ops.get(method, {}).get('description'))
        if desc and desc != class_doc:
            return desc
    return _first_line(act.__doc__)


def _extra_filters(paths, base, filters):
    known = set(filters) | STANDARD_PARAMS
    return {p['name']: p.get('description', '') for p in paths.get(base, {}).get('get', {}).get('parameters', [])
            if p.get('in') == 'query' and p['name'] not in known}


def _schema():
    from drf_spectacular.generators import SchemaGenerator
    return SchemaGenerator().get_schema(request=None, public=True)


@cache
def build_resources():
    """Every router resource: operations, fields, filters, search, ordering and actions (same shape as the MCP's
    catalog.json). Cached for the life of the worker: it only changes with a deploy."""
    from simplecrm.urls import router
    schema = _schema()
    paths, components = schema['paths'], schema['components']['schemas']
    resources = {}
    for prefix, viewset, _basename in router.registry:
        base, detail = f'/api/{prefix}/', f'/api/{prefix}/{{id}}/'
        ops = {
            'list': 'get' in paths.get(base, {}),
            'create': 'post' in paths.get(base, {}),
            'retrieve': 'get' in paths.get(detail, {}),
            'update': 'patch' in paths.get(detail, {}),
            'delete': 'delete' in paths.get(detail, {}),
        }
        src = _body_schema(paths.get(base, {}).get('post') or paths.get(detail, {}).get('patch'), components)
        if src is None:  # read-only resource: describe what it returns
            resp = (paths.get(detail, {}).get('get') or {}).get('responses', {}).get('200', {})
            ref = resp.get('content', {}).get('application/json', {}).get('schema', {}).get('$ref')
            src = components[_ref_name(ref)] if ref else {'properties': {}}
        fields = {k: compact_field(v, k in src.get('required', []), components)
                  for k, v in src.get('properties', {}).items()}
        actions = {}
        for act in viewset.get_extra_actions():
            if act.url_path in SKIP_ACTIONS:
                continue
            entry = {'detail': act.detail, 'methods': sorted(m.upper() for m in act.mapping)}
            if act.url_path in FILE_ACTIONS:
                entry['file'] = True
            desc = _action_description(paths, prefix, viewset, act)
            if desc:
                entry['description'] = desc
            actions[act.url_path] = entry
        if f'/api/{prefix}/export/' in paths:
            actions['export'] = {'detail': False, 'methods': ['GET'], 'file': True,
                                 'description': 'CSV of the list. Accepts the list filters.'}
        filters = _filters_of(viewset)
        doc = _first_line(viewset.__doc__)
        resources[prefix] = {
            'description': '' if doc.startswith('ViewSet mixin') else doc,
            'operations': [k for k, v in ops.items() if v],
            'fields': fields,
            'filters': filters,
            'extra_filters': _extra_filters(paths, base, filters),
            'search': list(getattr(viewset, 'search_fields', []) or []),
            'ordering': list(getattr(viewset, 'ordering_fields', []) or []),
            'actions': actions,
        }
    return resources


def api_version():
    from django.conf import settings
    return settings.SPECTACULAR_SETTINGS['VERSION']


@cache
def _viewsets():
    from simplecrm.urls import router
    return {prefix: viewset for prefix, viewset, _ in router.registry}


@cache
def field_sets():
    """(resource, field) -> choice-set key, for model fields whose choices are exactly one CHOICE_SETS enum."""
    from .choice_sets import CHOICE_SETS
    by_choices = {tuple(cls.choices): key for key, (cls, _cap) in CHOICE_SETS.items()}
    out = {}
    for prefix, viewset in _viewsets().items():
        qs = getattr(viewset, 'queryset', None)
        model = qs.model if qs is not None else getattr(getattr(viewset.serializer_class, 'Meta', None), 'model', None)
        if model is None:
            continue
        for f in model._meta.concrete_fields:
            key = by_choices.get(tuple(f.choices or ()))
            if key:
                out[(prefix, f.name)] = key
    return out


def _allowed(viewset, user, method, action):
    http = HttpRequest()
    http.method, http.path = method, '/api/'
    request = Request(http)
    request.user = user
    view = viewset()
    view.request, view.action, view.format_kwarg, view.args, view.kwargs = request, action, None, (), {}
    try:
        return all(p.has_permission(request, view) for p in view.get_permissions())
    except Exception:  # a permission class that needs a real request: leave the resource out, the API decides
        return False


def for_user(user, snapshot):
    """The resources this user may reach, with operations their role allows and enums from the registry."""
    viewsets, sets = _viewsets(), field_sets()
    out = {}
    for prefix, res in build_resources().items():
        vs = viewsets[prefix]
        ops = [op for op in res['operations'] if _allowed(vs, user, *OPERATIONS[op])]
        if not {'list', 'retrieve'} & set(ops):
            continue
        actions = {name: a for name, a in res['actions'].items()
                   if any(_allowed(vs, user, m, name.replace('-', '_')) for m in a['methods'])}
        fields = dict(res['fields'])
        for name, spec in res['fields'].items():
            key = sets.get((prefix, name))
            if key and 'enum' in spec:
                fields[name] = {**spec, 'enum': [o['code'] for o in snapshot.choices[key] if o['active']]}
        out[prefix] = {**res, 'operations': ops, 'actions': actions, 'fields': fields}
    return out
