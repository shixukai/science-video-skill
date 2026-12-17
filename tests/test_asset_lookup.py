"""Portable generic library lookup; metadata must never become media approval."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / 'scripts/find_3d_assets.py'
spec = importlib.util.spec_from_file_location('finder', path)
finder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(finder)

class AssetLookupTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def bundle(self, name, **records):
        root = self.root / name
        root.mkdir()
        (root / 'model.blend').write_bytes(b'Not a Blender file; lookup must not open or execute models.')
        (root / 'asset-index.json').write_text(json.dumps({'schema_version': 1, 'revision': name, **records}), encoding='utf-8')
        return root

    def lookup(self, *args):
        return self.run_lookup('--root', str(self.root), *args)

    def run_lookup(self, *args):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            code = finder.main(list(args))
        return code, json.loads(stream.getvalue())

    def test_library_root_precedence_and_legacy_profile(self):
        cli, env, local, legacy = (self.root / name for name in ('cli', 'env', 'local', 'legacy'))
        for directory in (cli, env, local, legacy):
            directory.mkdir()
        profile = self.root / 'series-profile.json'
        profile.write_text(json.dumps({'shared_3d_library': {'root': str(legacy)}}), encoding='utf-8')
        storage = self.root / 'video-storage.local.json'
        storage.write_text(json.dumps({'shared_3d_library_root': str(local)}), encoding='utf-8')
        with patch.object(finder, 'CONFIG_DIR', self.root), patch.dict(finder.os.environ, {finder.ROOT_ENV: str(env)}):
            self.assertEqual(self.run_lookup('--root', str(cli))[1]['root'], str(cli))
            self.assertEqual(self.run_lookup()[1]['root'], str(env))
            del finder.os.environ[finder.ROOT_ENV]
            self.assertEqual(self.run_lookup()[1]['root'], str(local))
            storage.write_text('{}', encoding='utf-8')
            self.assertEqual(self.run_lookup()[1]['root'], str(legacy))

    def test_missing_or_invalid_root_never_scans_other_directories(self):
        self.assertIsNone(finder.read_json(finder.CONFIG_DIR / 'series-profile.json')['shared_3d_library']['root'])
        profile = self.root / 'series-profile.json'
        profile.write_text(json.dumps({'shared_3d_library': {'root': None}}), encoding='utf-8')
        storage = self.root / 'video-storage.local.json'
        storage.write_text(json.dumps({'archive_root': str(self.root)}), encoding='utf-8')
        with (patch.object(finder, 'CONFIG_DIR', self.root), patch.dict(finder.os.environ),
              patch.object(finder, 'scan') as scan):
            finder.os.environ.pop(finder.ROOT_ENV, None)
            code, result = self.run_lookup()
            self.assertEqual((code, result['status']), (1, 'library_unavailable_or_not_visible'))
            self.assertIsNone(result['root'])
            self.assertIn(finder.ROOT_ENV, result['errors'][0]['error'])
            self.assertFalse(result['catalog_read'])
            storage.write_text(json.dumps({'shared_3d_library_root': str(self.root)}), encoding='utf-8')
            for invalid in ('', 'relative', str(self.root / 'missing')):
                with self.subTest(invalid=invalid):
                    finder.os.environ[finder.ROOT_ENV] = invalid
                    self.assertEqual(self.run_lookup()[0], 1)
            finder.os.environ[finder.ROOT_ENV] = str(self.root)
            self.assertEqual(self.run_lookup('--root', '')[0], 1)
            scan.assert_not_called()

    def test_generic_current_asset_and_exact_category(self):
        self.bundle('chip', kind='chip-manufacturing', current_asset={'file': 'model.blend', 'name': '晶圆工位'})
        code, result = self.lookup('--kind', 'chip-manufacturing', '--query', '晶圆')
        self.assertEqual(code, 0)
        self.assertEqual(result['results'][0]['file_status'], 'present')
        self.assertFalse(result['results'][0]['file_sha256_verified'])
        self.assertEqual(result['results'][0]['quality_status'], 'not_evaluated')
        self.assertEqual(self.lookup('--kind', 'engine')[1]['status'], 'no_matches')

    def test_environment_material_and_lighting_keywords(self):
        self.bundle('studio', assets=[{'id': kind, 'kind': kind, 'file': 'model.blend', 'keywords': ['厂房', '可复用']} for kind in ('environment', 'material', 'lighting')])
        result = self.lookup('--kind', 'environment', '--query', '厂房 可复用')[1]
        self.assertEqual([r['asset_id'] for r in result['results']], ['environment'])

    def test_legacy_index_still_works(self):
        self.bundle('legacy', current_engine={'file': 'model.blend'}, cooled_blade={'files': ['model.blend']})
        self.assertEqual([r['kind'] for r in self.lookup('--kind', 'engine')[1]['results']], ['engine'])

    def test_failed_and_historical_are_explicit_nondefault(self):
        self.bundle('old', assets=[{'kind': 'model', 'file': 'model.blend', 'status': status} for status in ('failed', 'historical')])
        self.assertEqual(self.lookup()[1]['status'], 'no_matches')
        rows = self.lookup('--include-supporting')[1]['results']
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r['non_default'] for r in rows))
        self.assertEqual({r['recorded_status'] for r in rows}, {'failed', 'historical'})

    def test_generic_parent_path_is_rejected(self):
        self.bundle('bad', current_asset={'kind': 'model', 'file': '../outside.blend'})
        code, result = self.lookup()
        self.assertEqual(code, 1)
        self.assertFalse(result['results'])
        self.assertTrue(result['errors'])

    def test_malformed_generic_array_is_reported(self):
        self.bundle('bad', assets={'file': 'model.blend'})
        self.assertEqual(self.lookup()[0], 1)

    def test_multiple_versions_do_not_promote_global_current(self):
        for name in ('one', 'two'):
            self.bundle(name, current_asset={'file': 'model.blend', 'kind': 'environment'})
        result = self.lookup()[1]
        self.assertEqual(len(result['results']), 2)
        self.assertTrue(result['multiple_indexes_require_selection'])
        self.assertTrue(all(r['current_scope'] == 'within_index' for r in result['results']))

    def test_unavailable_library_is_not_an_empty_catalog(self):
        self.root = self.root / 'missing'
        code, result = self.lookup()
        self.assertEqual(code, 1)
        self.assertEqual(result['status'], 'library_unavailable_or_not_visible')

    def test_catalog_deduplicates_legacy_but_keeps_later_additions(self):
        self.bundle('old', current_engine={'file': 'model.blend'})
        self.bundle('new', current_asset={'file': 'model.blend', 'kind': 'environment'})
        (self.root/'asset-catalog.json').write_text(json.dumps({'schema_version':1,'assets':[{
            'id':'old-engine','kind':'engine','asset_type':'model','file':'old/model.blend','status':'reusable'}]}),encoding='utf-8')
        data = self.lookup()[1]
        self.assertTrue(data['catalog_read'])
        self.assertEqual(len(data['results']),2)
        self.assertEqual([r['recorded_status'] for r in data['results'] if r['kind']=='engine'],['reusable'])
        self.assertEqual([r['asset_type'] for r in data['results'] if r['kind']=='engine'],['model'])

    def test_failed_filter_includes_nondefault_diagnostic(self):
        self.bundle('old', current_asset={'file':'model.blend','kind':'model'})
        (self.root/'asset-catalog.json').write_text(json.dumps({'schema_version':1,'assets':[{
            'kind':'model','file':'old/model.blend','status':'failed','non_default':True}]}),encoding='utf-8')
        self.assertEqual(self.lookup()[1]['status'],'no_matches')
        rows = self.lookup('--status','failed')[1]['results']
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['recorded_status'],'failed')

    def test_catalog_alias_prevents_duplicate_legacy_result(self):
        self.bundle('one', current_engine={'file':'model.blend'})
        self.bundle('two', current_engine={'file':'model.blend'})
        (self.root/'asset-catalog.json').write_text(json.dumps({'schema_version':1,'assets':[{
            'kind':'engine','file':'one/model.blend','aliases':['two/model.blend'],'status':'pending'}]}),encoding='utf-8')
        rows = self.lookup('--status','pending')[1]['results']
        self.assertEqual(len(rows),1)

    def test_catalog_path_escape_is_reported(self):
        (self.root/'asset-catalog.json').write_text(json.dumps({'schema_version':1,'assets':[{
            'kind':'model','file':'../outside.blend','status':'pending'}]}),encoding='utf-8')
        code, result = self.lookup()
        self.assertEqual(code,1)
        self.assertTrue(result['errors'])

    def test_pending_filter_includes_nondefault_history(self):
        self.bundle('historic', current_asset={'file':'model.blend','kind':'model'})
        (self.root/'asset-catalog.json').write_text(json.dumps({'schema_version':1,'assets':[{
            'kind':'model','file':'historic/model.blend','status':'pending','non_default':True}]}),encoding='utf-8')
        self.assertEqual(self.lookup()[1]['status'],'no_matches')
        self.assertEqual(len(self.lookup('--status','pending')[1]['results']),1)

    def test_large_catalog_query_does_not_stat_unmatched_files(self):
        self.bundle('one', current_asset={'file':'model.blend','kind':'model'})
        records = [{'kind':'model','file':f'missing-{i}.blend','name':f'other-{i}','status':'pending'} for i in range(300)]
        records.append({'kind':'model','file':'one/model.blend','name':'needle','status':'pending'})
        (self.root/'asset-catalog.json').write_text(json.dumps({'schema_version':1,'catalog_type':'deduplicated_3d','assets':records}),encoding='utf-8')
        with patch.object(finder,'reference',wraps=finder.reference) as refs:
            result = self.lookup('--query','needle')[1]
        self.assertEqual(len(result['results']),1)
        self.assertLessEqual(refs.call_count,2)

if __name__ == '__main__':
    unittest.main()
