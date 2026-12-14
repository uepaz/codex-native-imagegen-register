"""Release contents, source delivery, and Windows launcher smoke tests."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('bundle', ROOT / 'scripts/build_bundle.py')
bundle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bundle)


class BundleTests(unittest.TestCase):
    def test_readable_source_and_all_checksums_match(self):
        files = bundle.release_contents(ROOT)
        launcher = files[bundle.NAME + '.ps1'].decode('utf-8-sig')
        self.assertEqual(files['src/native_imagegen_register.py'], (ROOT / 'src/native_imagegen_register.py').read_bytes())
        self.assertIn("'src\\native_imagegen_register.py'", launcher)
        self.assertNotIn('FromBase64String', launcher)
        self.assertNotIn('GzipStream', launcher)
        self.assertNotIn('__PAYLOAD__', launcher)
        self.assertIn("[Alias('Profile')]", launcher)
        self.assertIn("@('--profile',$CodexProfile)", launcher)
        for line in files['SHA256SUMS.txt'].decode().splitlines():
            digest, name = line.split('  ', 1)
            self.assertEqual(hashlib.sha256(files[name]).hexdigest(), digest)
        for action in bundle.ACTIONS:
            self.assertIn(f'-Action {action.title()} %*', files[action + '.cmd'].decode())

    def test_build_is_repeatable_and_excludes_unlisted_files(self):
        with tempfile.TemporaryDirectory(prefix='imagegen-bundle-test-') as td:
            root = Path(td)
            for name in bundle.RELEASE_FILES:
                dest = root / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, dest)
            (root / 'auth.json').write_text('{"synthetic":"never-package"}')
            first = bundle.build(root)
            snapshots = [p.read_bytes() for p in first]
            self.assertEqual([p.read_bytes() for p in bundle.build(root)], snapshots)
            with zipfile.ZipFile(first[1]) as archive:
                self.assertEqual(set(archive.namelist()), {
                    bundle.NAME + '/' + name for name in bundle.release_contents(root)
                })
                self.assertFalse(any(name.endswith('/auth.json') for name in archive.namelist()))

    @unittest.skipUnless(shutil.which('powershell.exe'), 'Windows PowerShell unavailable')
    def test_windows_launcher_parses_and_status_is_json(self):
        with tempfile.TemporaryDirectory(prefix='imagegen-launcher-test-') as td:
            root = Path(td)
            launcher = root / 'launcher.ps1'
            files = bundle.release_contents(ROOT)
            launcher.write_bytes(files[bundle.NAME + '.ps1'])
            (root / 'src').mkdir()
            (root / 'src/native_imagegen_register.py').write_bytes(files['src/native_imagegen_register.py'])
            path = str(launcher).replace("'", "''")
            command = ("$tokens=$null; $errors=$null; "
                       f"$null=[System.Management.Automation.Language.Parser]::ParseFile('{path}',[ref]$tokens,[ref]$errors); "
                       "if ($errors.Count) { $errors | ForEach-Object { Write-Output $_.Message }; exit 1 }")
            parsed = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', command],
                                    capture_output=True, timeout=30)
            self.assertEqual(parsed.returncode, 0, parsed.stdout + parsed.stderr)
            result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive',
                                     '-ExecutionPolicy', 'Bypass', '-File', str(launcher),
                                     '-Action', 'Status', '-CodexHome', str(root / 'empty-home')],
                                    capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout.decode('utf-8-sig'))['state'], 'NOT_INSTALLED')
            rejected = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive',
                                       '-ExecutionPolicy', 'Bypass', '-File', str(launcher),
                                       '-Action', 'Status', '-Profile', 'review',
                                       '-CodexHome', str(root / 'empty-home')],
                                      capture_output=True, timeout=30)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn(b'Profile is only valid', rejected.stdout + rejected.stderr)
            # The top-level dist launcher also works next to an extracted bundle.
            nested = root / bundle.NAME / 'src'
            nested.mkdir(parents=True)
            source = nested / 'native_imagegen_register.py'
            source.write_bytes(files['src/native_imagegen_register.py'])
            (root / 'src/native_imagegen_register.py').unlink()
            args = ['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                    '-File', str(launcher), '-Action', 'Status', '-CodexHome', str(root / 'empty-home')]
            fallback = subprocess.run(args, capture_output=True, timeout=30)
            self.assertEqual(fallback.returncode, 0, fallback.stdout + fallback.stderr)
            self.assertEqual(json.loads(fallback.stdout.decode('utf-8-sig'))['state'], 'NOT_INSTALLED')
            source.unlink()
            missing = subprocess.run(args, capture_output=True, timeout=30)
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn(b'Python source is missing', missing.stdout + missing.stderr)


if __name__ == '__main__':
    unittest.main()
