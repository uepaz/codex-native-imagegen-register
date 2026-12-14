"""Opt-in real-backend tests using only a loopback mock and synthetic keys."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('native_probe_registration', ROOT / 'src/native_imagegen_register.py')
reg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reg)
BACKEND = os.environ.get('NATIVE_IMAGEGEN_TEST_BACKEND')


@unittest.skipUnless(BACKEND, 'Set NATIVE_IMAGEGEN_TEST_BACKEND to the app-bundled codex.exe')
class NativeProbeTests(unittest.TestCase):
    def test_api_key_login_before_and_after_repair(self):
        with tempfile.TemporaryDirectory(prefix='imagegen-key-test-') as td:
            home = Path(td)
            (home / 'auth.json').write_bytes(b'{"auth_mode":"apikey","OPENAI_API_KEY":"synthetic-test-key"}')
            config = {
                'model': 'gpt-6.3-astra', 'model_provider': 'relay',
                'model_providers': {'relay': {
                    'base_url': 'https://relay.invalid/v1',
                    'http_headers': {reg.ACTOR_HEADER: 'synthetic-relay-value'},
                    'requires_openai_auth': True,
                }},
                'features': {'image_generation': True, 'defer_image_generation': True},
            }
            (home / 'config.toml').write_bytes(reg.dump_toml(config))
            proposal = reg.plan(home)
            result = reg.native_probe(Path(BACKEND), proposal, compare_current=True)
            before = result['current_api_key_probe']
            self.assertTrue(before['api_key_account_seen'], before)
            self.assertEqual(before['stage'], 'NATIVE_SCHEMA_NOT_ADVERTISED')
            self.assertTrue(result['passed'], result)
            self.assertTrue(result['app_server_probe']['image_item_completed'])
            self.assertTrue(result['native_image_returned_to_model'])
            for name, data in proposal['before'].items():
                self.assertEqual((home / name).read_bytes(), data)

    def test_base_and_separate_profile_roundtrips(self):
        version = reg.probe_backend_version(Path(BACKEND))
        self.assertTrue(version.get('ok'), version)
        for profile in (None, 'review'):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory(prefix='imagegen-native-test-') as td:
                home = Path(td)
                config = {
                    'model': 'gpt-6.1-sol', 'model_provider': 'synthetic_relay',
                    'model_providers': {'synthetic_relay': {
                        'base_url': 'https://relay.invalid/v1',
                        'experimental_bearer_token': reg.PROBE_KEY,
                        'requires_openai_auth': True,
                    }},
                    'features': {'image_generation': False, 'code_mode': {
                        'direct_only_tool_namespaces': []}},
                }
                (home / 'config.toml').write_bytes(reg.dump_toml(config))
                if profile:
                    (home / 'review.config.toml').write_text('model = "gpt-6.1-sol"\n')
                proposal = reg.plan(home, profile=profile)
                result = reg.native_probe(Path(BACKEND), proposal, version)
                self.assertTrue(result['passed'], result)
                self.assertTrue(result['app_server_probe']['passed'])
                self.assertEqual(result['diagnostics']['stage'], 'LOCAL_NATIVE_ROUNDTRIP_PASSED')
                self.assertEqual(result['profile_loader_tested'], profile is not None)
                self.assertEqual(result['transport_tested'], 'http_sse')
                self.assertFalse(result['upstream_relay_tested'])
                self.assertFalse(result['websocket_tested'])
                for name, data in proposal['before'].items():
                    if data is None:
                        self.assertFalse((home / name).exists())
                    else:
                        self.assertEqual((home / name).read_bytes(), data)
                with reg.locked(home) as root:
                    installed = reg.commit(home, proposal, result, root)
                self.assertTrue(installed['files_match_installed_snapshot'])
                if profile:
                    self.assertEqual((home / 'config.toml').read_bytes(), proposal['before']['config.toml'])
                self.assertEqual(reg.restore(home)['state'], 'RESTORED')
                for name, data in proposal['before'].items():
                    if data is None:
                        self.assertFalse((home / name).exists())
                    else:
                        self.assertEqual((home / name).read_bytes(), data)


if __name__ == '__main__':
    unittest.main()
