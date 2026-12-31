"""Test the offline upgrade inputs without running setup or modifying Windows."""
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

SETUP = Path(__file__).resolve().parent
sys.path.insert(0, str(SETUP))
import upgrade


class UpgradeHistoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = upgrade.load_sources(SETUP / 'previous.json')
        nsis = (SETUP / 'setup.nsi').read_text('utf-8-sig')
        cls.target = re.search(r'^!define VER "(v[0-9.]+)"', nsis, re.M)[1]
        cls.latest = cls.sources[max(cls.sources, key=upgrade._version)]
        cls.fixture = upgrade._index(cls.latest['files'].items())
        cls.fixture.pop('uninstall.exe')

    def test_every_published_patch_is_supported(self):
        changelog = (SETUP.parent / 'CHANGELOG.md').read_text('utf-8-sig')
        upgrade.check_coverage(self.sources, self.target, changelog)
        for old in self.sources:
            incomplete = self.sources.copy()
            del incomplete[old]
            with self.assertRaises(ValueError):
                upgrade.check_coverage(incomplete, self.target, changelog)
        self.assertTrue({'v1.0.0', 'v1.0.1', 'v1.0.2', 'v1.0.3'} <= self.sources.keys())
        self.assertNotIn(self.target, self.sources)

    def test_wizard_and_helper_share_one_product_and_target(self):
        upgrade.check_target(self.sources, self.target, SETUP)
        with self.assertRaises(ValueError):
            upgrade.check_target({'v1.0.0': dict(self.latest, id='another-product')}, self.target, SETUP)
        with self.assertRaises(ValueError):
            upgrade.check_target(self.sources, self.latest['version'], SETUP)

    def test_each_inventory_preserves_exact_old_and_new_file_sets(self):
        for version, spec in self.sources.items():
            with self.subTest(version=version):
                content = upgrade._inventory(spec, self.fixture, self.target, 1)
                header, *entries = content.splitlines()
                self.assertEqual(header.split('\t')[3:5], [version, self.target])
                rows = [r.split('\t') for r in entries]
                before = {name.replace('\\', '/'): old for old, _, name in rows if old != '-'}
                after = {name.replace('\\', '/'): new for _, new, name in rows if new != '-'}
                self.assertEqual(before, spec['files'])
                self.assertEqual(after, {**self.latest['files'], 'Uninstall.exe': '*'})
                self.assertEqual(len(rows), len({name.casefold() for _, _, name in rows}))
                with self.assertRaises(ValueError):
                    upgrade._inventory(spec, self.fixture, version, 1)
        with self.assertRaises(ValueError):
            upgrade._inventory(self.latest, self.fixture, 'v1.0.0', 1)

    def test_missing_uninstaller_and_ambiguous_or_reserved_files_are_rejected(self):
        incomplete = self.latest['files'].copy()
        del incomplete['Uninstall.exe']
        with self.assertRaises(ValueError):
            upgrade._inventory(dict(self.latest, files=incomplete), self.fixture, self.target, 1)
        for name in ['../app.exe', 'NUL.txt', '/absolute', 'foo\\..\\bar', 'foo:bar', 'test.']:
            with self.assertRaises(ValueError):
                upgrade._index([(name, '0' * 64)])
        with self.assertRaises(ValueError):
            upgrade._index([('dir/File', '0' * 64), ('DIR\\file', '1' * 64)])

    def test_wrong_delta_or_base_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder) / 'previous.json'
            base.write_bytes((SETUP / base.name).read_bytes())
            path = base.with_name('upgrade-history.json')
            data = json.loads((SETUP / path.name).read_text('utf-8-sig'))
            data['releases']['v1.0.0']['changes']['Uninstall.exe'] = '0' * 64
            path.write_text(json.dumps(data), encoding='utf-8')
            with self.assertRaises(ValueError):
                upgrade.load_sources(base)
            data['base'] = 'v0.0.0'
            path.write_text(json.dumps(data), encoding='utf-8')
            with self.assertRaises(ValueError):
                upgrade.load_sources(base)


if __name__ == '__main__':
    unittest.main()
