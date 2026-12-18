import json
import io
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import release_metadata as release
from generate_sweet_suite_manifest import artifact_specs, generate
from verify_release_metadata import verify


class ReleaseMetadataTests(TestCase):
    def test_single_source_generates_sidecar_and_windows_resource(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'src/rally_connect_input_csv_maker').mkdir(parents=True)
            (root / 'VERSION').write_text('2.7.3\n')
            with patch.object(release, 'ROOT', root):
                target = release.prepare()
                self.assertEqual(json.loads((target / 'app-version.json').read_text()),
                                 {'appId': release.APP_ID, 'version': '2.7.3'})
                self.assertIn("ProductVersion', '2.7.3'", (target / 'windows-version.txt').read_text())
                self.assertEqual((root / 'src/rally_connect_input_csv_maker/_version.txt').read_text().strip(), '2.7.3')

    def test_manifest_specs_include_only_lite_and_exclude_mapping_files(self):
        specs = artifact_specs('1.2.0')
        self.assertEqual(len(specs), 4)
        self.assertEqual({row[0] for row in specs}, {'macos', 'windows', 'linux'})
        self.assertTrue(all('Lite' in row[3] and 'Mapping' not in row[3] for row in specs))

    def test_manifest_rejects_insecure_base_url(self):
        with self.assertRaises(ValueError):
            generate(Path('.'), 'http://example.com')

    def test_sidecar_wrong_id_is_rejected(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'app-version.json').write_text(json.dumps({'appId': 'lite', 'version': release.release_version()}))
            with self.assertRaises(AssertionError):
                verify(folder)

    def test_mac_only_release_retains_other_platform_versions(self):
        import hashlib
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'downloads').mkdir()
            (root / 'downloads' / artifact_specs('1.3.0')[0][3]).write_bytes(b'new mac')
            old_record = dict(version='1.2.0', os='windows', arch='x64', format='zip',
                              url='https://example.com/windows.zip', sha256=hashlib.sha256(b'old windows').hexdigest())
            (root / 'sweet-suite-release.json').write_text(json.dumps(
                dict(schemaVersion=1, appId=release.APP_ID, downloads=[old_record])))
            def response(url, **kwargs):
                stream = io.BytesIO(b'old windows' if url.endswith('windows.zip') else b'new mac')
                stream.url = url
                return stream
            with patch('generate_sweet_suite_manifest.release_version', return_value='1.3.0'), patch('generate_sweet_suite_manifest.urlopen', side_effect=response):
                manifest = generate(root, 'https://example.com', ['macos'])
            self.assertEqual(manifest['downloads'][0], old_record)
            self.assertEqual(manifest['downloads'][1]['version'], '1.3.0')
            self.assertEqual(manifest['downloads'][1]['os'], 'macos')

    def test_manifest_requires_matching_published_bytes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'downloads').mkdir()
            for _, _, _, name in artifact_specs('1.2.0'):
                (root / 'downloads' / name).write_bytes(b'final package')
            def response(url, **kwargs):
                stream = io.BytesIO(b'final package')
                stream.url = url
                return stream
            with patch('generate_sweet_suite_manifest.release_version', return_value='1.2.0'), patch('generate_sweet_suite_manifest.urlopen', side_effect=response):
                manifest = generate(root, 'https://example.com')
            self.assertEqual(manifest['schemaVersion'], 1)
            self.assertEqual(manifest['appId'], release.APP_ID)
            self.assertTrue(all(len(row['sha256']) == 64 and row['version'] == '1.2.0' for row in manifest['downloads']))
            with patch('generate_sweet_suite_manifest.release_version', return_value='1.2.0'), patch('generate_sweet_suite_manifest.urlopen', side_effect=response):
                first = artifact_specs('1.2.0')[0][3]
                (root / 'downloads' / first).write_bytes(b'changed package')
                with self.assertRaisesRegex(ValueError, 'Published bytes differ'):
                    generate(root, 'https://example.com')
