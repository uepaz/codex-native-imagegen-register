"""Profile selection and recovery regressions; only synthetic credentials are used."""
from __future__ import annotations

import copy
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('registration', ROOT / 'src/native_imagegen_register.py')
reg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reg)
check_conflicts = reg.check_conflicts


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='imagegen-profile-test-')
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.base = {
            'model': 'base-model', 'model_provider': 'relay',
            'model_providers': {'relay': {
                'name': 'Synthetic relay', 'base_url': 'https://relay.invalid/v1',
                'experimental_bearer_token': reg.PROBE_KEY,
                'http_headers': {'x-inherited': 'preserve'},
            }},
            'features': {'image_generation': False, 'code_mode': {
                'enabled': False, 'direct_only_tool_namespaces': ['keep']}},
        }
        self.profile = {'model': 'profile-model', 'model_providers': {'relay': {
            'base_url': 'https://profile.invalid/v1',
            'supports_websockets': True,
        }}}
        self.write('config.toml', self.base)
        self.write('review.config.toml', self.profile)
        self.original = {p.name: p.read_bytes() for p in self.home.iterdir()}
        self.addCleanup(patch.stopall)
        patch.object(reg, 'check_conflicts').start()
        patch.object(reg, 'ensure_app_closed').start()
        # Transaction behavior is under test, Windows ACL provisioning is not.
        patch.object(reg, 'secure_path').start()

    def write(self, name, config):
        (self.home / name).write_bytes(reg.dump_toml(config))

    def install_plan(self, proposal):
        with reg.locked(self.home) as root:
            return reg.commit(self.home, proposal, {'passed': True}, root)

    def test_profile_uses_merged_provider_and_only_modifies_selected_file(self):
        p = reg.plan(self.home, profile='review')
        self.assertEqual(p['model'], 'profile-model')
        self.assertEqual(p['config']['model_providers']['relay']['base_url'], 'https://profile.invalid/v1')
        self.assertEqual(p['after']['config.toml'], self.original['config.toml'])
        profile = reg.parse_config(p['after']['review.config.toml'])
        self.assertTrue(profile['features']['image_generation'])
        self.assertEqual(profile['features']['code_mode']['direct_only_tool_namespaces'], ['keep', 'image_gen'])
        self.assertFalse(profile['features']['code_mode']['enabled'])
        self.assertTrue(profile['model_providers']['relay']['supports_websockets'])
        self.assertNotIn('experimental_bearer_token', profile['model_providers']['relay'])
        self.assertEqual(reg.probe_authentication(p), ({'experimental_bearer_token': reg.PROBE_KEY}, {}))

    def test_profile_can_define_its_own_provider(self):
        other = copy.deepcopy(self.base['model_providers']['relay'])
        self.profile.update(model_provider='other', model_providers={'other': other})
        self.write('review.config.toml', self.profile)
        p = reg.plan(self.home, profile='review')
        self.assertEqual(p['provider_id'], 'other')
        self.assertEqual(p['after']['config.toml'], self.original['config.toml'])

    def test_complete_profile_does_not_require_a_base_config_file(self):
        (self.home / 'config.toml').unlink()
        self.write('review.config.toml', self.base)
        original = (self.home / 'review.config.toml').read_bytes()
        p = reg.plan(self.home, profile='review')
        self.assertIsNone(p['after']['config.toml'])
        self.install_plan(p)
        self.assertFalse((self.home / 'config.toml').exists())
        self.assertEqual(reg.restore(self.home)['state'], 'RESTORED')
        self.assertEqual((self.home / 'review.config.toml').read_bytes(), original)

    def test_no_profile_does_not_guess_from_existing_profile_files(self):
        p = reg.plan(self.home)
        self.assertEqual(p['model'], 'base-model')
        self.assertNotIn('review.config.toml', p['after'])
        self.assertEqual((self.home / 'review.config.toml').read_bytes(), self.original['review.config.toml'])

    def test_missing_or_unsafe_profile_does_not_fall_back_to_base(self):
        for name in ('missing', '../review', 'a.b', '', 'review/other', 'review\\other'):
            with self.subTest(name=name), self.assertRaises(reg.SetupError):
                reg.plan(self.home, profile=name)

    def test_legacy_selector_requires_explicit_migration(self):
        self.base.update(profile='review', profiles={'review': {'model': 'obsolete'}})
        self.write('config.toml', self.base)
        with self.assertRaisesRegex(reg.SetupError, '旧|迁移'):
            reg.plan(self.home, profile='review')

    def test_profile_login_constraints_are_not_ignored(self):
        self.profile['forced_login_method'] = 'chatgpt'
        self.write('review.config.toml', self.profile)
        # Exercise the actual policy check after merging the profile.
        with patch.object(reg, 'check_conflicts', wraps=check_conflicts):
            with self.assertRaises(reg.SetupError):
                reg.plan(self.home, profile='review')

    def test_install_restore_and_auth_refresh(self):
        p = reg.plan(self.home, profile='review')
        result = self.install_plan(p)
        self.assertTrue(result['files_match_installed_snapshot'])
        self.assertEqual((self.home / 'config.toml').read_bytes(), self.original['config.toml'])
        (self.home / 'auth.json').write_text('{"refresh":"synthetic-new-login"}')
        restored = reg.restore(self.home)
        self.assertEqual(restored['state'], 'RESTORED')
        self.assertEqual((self.home / 'review.config.toml').read_bytes(), self.original['review.config.toml'])
        self.assertEqual(json.loads((self.home / 'auth.json').read_text()), {'refresh': 'synthetic-new-login'})

    def test_changed_profile_is_protected_on_restore(self):
        self.install_plan(reg.plan(self.home, profile='review'))
        changed = (self.home / 'review.config.toml').read_bytes() + b'\n# user edit\n'
        (self.home / 'review.config.toml').write_bytes(changed)
        with self.assertRaises(reg.SetupError):
            reg.restore(self.home)
        result = reg.restore(self.home, force=True)
        self.assertEqual((Path(result['pre_restore_backup']) / 'review.config.toml').read_bytes(), changed)

    def test_concurrent_base_or_profile_edit_aborts_before_writing(self):
        for filename in ('config.toml', 'review.config.toml'):
            with self.subTest(filename=filename):
                for name, data in self.original.items():
                    (self.home / name).write_bytes(data)
                p = reg.plan(self.home, profile='review')
                changed = self.original[filename] + b'\n# concurrent edit\n'
                (self.home / filename).write_bytes(changed)
                with self.assertRaises(reg.SetupError):
                    self.install_plan(p)
                self.assertEqual((self.home / filename).read_bytes(), changed)

    def test_repeated_profile_install_is_byte_stable(self):
        self.install_plan(reg.plan(self.home, profile='review'))
        p = reg.plan(self.home, profile='review')
        self.assertEqual(p['before'], p['after'])

    def test_old_two_file_backup_remains_restorable(self):
        self.install_plan(reg.plan(self.home))
        self.assertEqual(reg.restore(self.home)['state'], 'RESTORED')
        self.assertEqual((self.home / 'config.toml').read_bytes(), self.original['config.toml'])

    def test_failed_commit_rolls_back_profile_and_keeps_prior_recovery_point(self):
        first = self.install_plan(reg.plan(self.home))
        old_pointer = (self.home / reg.STATE_DIR / 'active.json').read_bytes()
        p = reg.plan(self.home, profile='review')
        real_write_json = reg.write_json

        def fail_installed_manifest(path, obj, staging):
            if path.name == 'manifest.json' and obj.get('phase') == 'installed':
                raise OSError('synthetic write failure')
            return real_write_json(path, obj, staging)

        with patch.object(reg, 'write_json', side_effect=fail_installed_manifest):
            with self.assertRaises(reg.SetupError):
                self.install_plan(p)
        self.assertEqual((self.home / 'review.config.toml').read_bytes(), self.original['review.config.toml'])
        self.assertEqual((self.home / reg.STATE_DIR / 'active.json').read_bytes(), old_pointer)
        self.assertEqual(reg.status(self.home)['backup'], first['backup'])

    def test_no_op_in_other_scope_keeps_last_actual_restore_point(self):
        self.install_plan(reg.plan(self.home, profile='review'))
        last = self.install_plan(reg.plan(self.home))
        with patch.object(reg, 'native_probe', return_value={'passed': True}), patch('sys.stdout', new=io.StringIO()):
            out = reg.install(self.home, Path('unused'), profile='review')
        self.assertFalse(out['files_modified'])
        self.assertEqual(out['checked_configuration']['profile'], 'review')
        self.assertEqual(reg.status(self.home)['backup'], last['backup'])
        self.assertIsNone(reg.status(self.home)['configuration']['profile'])

    def test_auth_json_key_only_is_added_to_selected_profile(self):
        self.base['model_providers']['relay'].pop('experimental_bearer_token')
        self.write('config.toml', self.base)
        auth = b'{"auth_mode":"apikey","OPENAI_API_KEY":"synthetic-auth-json-key"}'
        (self.home / 'auth.json').write_bytes(auth)
        p = reg.plan(self.home, profile='review')
        provider = reg.parse_config(p['after']['review.config.toml'])['model_providers']['relay']
        self.assertEqual(provider['experimental_bearer_token'], 'synthetic-auth-json-key')
        self.assertEqual(p['after']['config.toml'], (self.home / 'config.toml').read_bytes())
        self.assertEqual(p['after']['auth.json'], auth)

    def test_inherited_environment_key_is_used_without_exposing_real_name(self):
        provider = self.base['model_providers']['relay']
        provider.pop('experimental_bearer_token')
        provider['env_key'] = 'SYNTHETIC_AUDIT_API_KEY'
        self.write('config.toml', self.base)
        with patch.object(reg, 'local_environment', return_value=('synthetic-env-value', 'process')):
            p = reg.plan(self.home, profile='review')
            credentials, env = reg.probe_authentication(p)
        self.assertEqual(credentials, {'env_key': 'NATIVE_IMAGEGEN_PROBE_API_KEY'})
        self.assertEqual(env, {'NATIVE_IMAGEGEN_PROBE_API_KEY': reg.PROBE_KEY})

    def test_profile_cannot_silently_keep_inherited_actor_overrides(self):
        for field in ('http_headers', 'env_http_headers'):
            with self.subTest(field=field):
                config = copy.deepcopy(self.base)
                config['model_providers']['relay'].setdefault(field, {})['X-OpenAI-Actor-Authorization'] = 'synthetic'
                self.write('config.toml', config)
                with self.assertRaisesRegex(reg.SetupError, '继承'):
                    reg.plan(self.home, profile='review')

    def test_repair_preserves_relay_header_and_inherits_it_without_copying(self):
        provider = self.base['model_providers']['relay']
        provider['requires_openai_auth'] = True
        provider['http_headers'][reg.ACTOR_HEADER] = 'synthetic-relay-value'
        self.write('config.toml', self.base)
        for profile in (None, 'review'):
            with self.subTest(profile=profile):
                proposal = reg.plan(self.home, profile)
                effective = reg.effective_config(proposal['after'], profile)
                repaired = effective['model_providers']['relay']
                self.assertFalse(repaired['requires_openai_auth'])
                self.assertEqual(repaired['http_headers'], provider['http_headers'])
                self.assertFalse(proposal['summary']['added_noncredential_actor_header'])
                self.assertNotIn('synthetic-relay-value', json.dumps(proposal['summary']))
                if profile:
                    self.assertNotIn(b'synthetic-relay-value', proposal['after']['review.config.toml'])

    def test_missing_header_in_proposed_bytes_cannot_pass_the_probe(self):
        proposal = reg.plan(self.home)
        config = reg.parse_config(proposal['after']['config.toml'])
        config['model_providers']['relay']['http_headers'].pop(reg.ACTOR_HEADER)
        proposal['after']['config.toml'] = reg.dump_toml(config)
        with self.assertRaises(reg.SetupError):
            reg.probe_authentication(proposal)

    def test_missing_inherited_model_catalog_aborts_without_writes(self):
        self.base['model_catalog_json'] = 'missing-models.json'
        self.write('config.toml', self.base)
        with self.assertRaises(reg.SetupError):
            reg.plan(self.home, profile='review')
        self.assertEqual((self.home / 'review.config.toml').read_bytes(), self.original['review.config.toml'])

    def test_manifest_cannot_restore_a_path_outside_home(self):
        result = self.install_plan(reg.plan(self.home, profile='review'))
        manifest = Path(result['backup']) / 'manifest.json'
        obj = json.loads(manifest.read_bytes())
        for field in ('before', 'after'):
            obj[field]['../outside.config.toml'] = obj[field].pop('review.config.toml')
        manifest.write_text(json.dumps(obj))
        with self.assertRaises(reg.SetupError):
            reg.restore(self.home, force=True)

    def test_cli_rejects_profile_for_status_and_restore(self):
        for action in ('status', 'restore'):
            with self.subTest(action=action), patch('sys.stderr', new=io.StringIO()):
                self.assertEqual(reg.main([action, '--home', str(self.home), '--profile', 'review']), 1)


if __name__ == '__main__':
    unittest.main()
