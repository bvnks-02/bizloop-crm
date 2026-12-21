"""Config registry: version counter and per-worker snapshot (spec 003 §7.1)."""
from django.db import transaction
from django.db.models import F
from django.test import override_settings

from config import registry
from config.choice_sets import CHOICE_SETS
from config.models import ConfigVersion

from .base import BizloopTestCase


@override_settings(CONFIG_VERSION_CHECK_INTERVAL=0)
class ConfigRegistryTests(BizloopTestCase):
    def test_bump_increments(self):
        v = registry.current_version()
        self.assertEqual(registry.bump(), v + 1)
        self.assertEqual(registry.current_version(), v + 1)

    def test_missing_row_serves_version_1(self):
        ConfigVersion.objects.all().delete()
        registry.reset()
        self.assertEqual(registry.current_version(), 1)
        self.assertTrue(ConfigVersion.objects.filter(pk=1).exists())

    def test_other_worker_sees_bump(self):
        before = registry.get().version
        ConfigVersion.objects.filter(pk=1).update(version=F('version') + 1)  # another worker's write
        self.assertEqual(registry.get().version, before + 1)

    @override_settings(CONFIG_VERSION_CHECK_INTERVAL=60)
    def test_interval_caches_version(self):
        registry.current_version()
        with self.assertNumQueries(0):
            registry.current_version()
            registry.get()

    def test_rolled_back_bump_not_cached(self):
        before = registry.current_version()
        try:
            with transaction.atomic():
                registry.bump()
                raise RuntimeError('config write failed')
        except RuntimeError:
            pass
        self.assertEqual(registry.current_version(), before)
        self.assertEqual(registry.get().version, before)

    def test_choice_sets_match_textchoices(self):
        snap = registry.get()
        for key, (cls, _cap) in CHOICE_SETS.items():
            self.assertEqual([o['code'] for o in snap.choices[key]], [c.value for c in cls], key)
        stage = snap.choices['deal.stage'][5]
        self.assertEqual(stage['code'], 'WON')
        self.assertEqual(stage['label'], {'en': 'Won', 'fr': None, 'ar': None})
        self.assertEqual(stage['order'], 50)
        self.assertTrue(stage['active'] and stage['system'])

    def test_snapshot_is_immutable(self):
        with self.assertRaises(Exception):
            registry.get().version = 99
