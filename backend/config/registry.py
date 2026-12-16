"""The configuration every request reads, cached per worker and keyed by ConfigVersion (spec 003 §7.1).

gunicorn runs several workers with a per-process cache, so a change made in one worker reaches the others through
the version row: each worker re-reads it at most every CONFIG_VERSION_CHECK_INTERVAL seconds and rebuilds its
snapshot when it moved. The worker that made the change updates itself when the transaction commits, so a rolled-back
configuration write never leaves a worker on a version the database does not have.
"""
import threading
import time
from dataclasses import dataclass, field
from types import MappingProxyType

from django.conf import settings
from django.db import transaction
from django.db.models import F

_lock = threading.Lock()
_state = {'version': None, 'checked_at': 0.0, 'snapshot': None}


@dataclass(frozen=True)
class Snapshot:
    version: int
    choices: MappingProxyType = field(default_factory=lambda: MappingProxyType({}))


def reset():
    """Forget this worker's cached state (tests, and after a bump in this worker)."""
    with _lock:
        _state.update(version=None, checked_at=0.0, snapshot=None)


def _read_version():
    from .models import ConfigVersion
    v = ConfigVersion.objects.filter(pk=1).values_list('version', flat=True).first()
    if v is None:
        v = ConfigVersion.objects.get_or_create(pk=1, defaults={'version': 1})[0].version
    return v


def current_version():
    interval = getattr(settings, 'CONFIG_VERSION_CHECK_INTERVAL', 1.0)
    now = time.monotonic()
    with _lock:
        if _state['version'] is not None and now - _state['checked_at'] < interval:
            return _state['version']
    v = _read_version()
    with _lock:
        _state['version'], _state['checked_at'] = v, now
    return v


def bump():
    """Raise the configuration version inside the caller's transaction. Call it from every config write."""
    from .models import ConfigVersion
    _read_version()  # make sure the row exists
    ConfigVersion.objects.filter(pk=1).update(version=F('version') + 1)
    v = ConfigVersion.objects.filter(pk=1).values_list('version', flat=True).first()
    transaction.on_commit(lambda: _remember(v))
    return v


def _remember(v):
    with _lock:
        _state.update(version=v, checked_at=time.monotonic(), snapshot=None)


def _option(i, choice):
    return MappingProxyType({'code': choice.value, 'label': {'en': str(choice.label), 'fr': None, 'ar': None},
                             'meaning': None, 'order': i * 10, 'color': None, 'active': True, 'system': True})


def _build(version):
    from .choice_sets import CHOICE_SETS
    choices = {key: tuple(_option(i, c) for i, c in enumerate(cls)) for key, (cls, _cap) in CHOICE_SETS.items()}
    return Snapshot(version=version, choices=MappingProxyType(choices))


def get():
    """The configuration snapshot for the current version."""
    v = current_version()
    with _lock:
        snap = _state['snapshot']
        if snap is not None and snap.version == v:
            return snap
    snap = _build(v)
    with _lock:
        if _state['version'] == v:
            _state['snapshot'] = snap
    return snap
