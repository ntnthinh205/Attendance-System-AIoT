"""Refactor regressions: old commands and canonical packages share behavior/data paths."""
import importlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from host.api.app import create_app
from host.gallery.database import FaceDatabase
from host.gallery.snapshot import gallery
from host.paths import DEVICE_DIR, FACES_PATH, PROJECT_ROOT
from host.viewer.app import PAGE


class EntrypointTests(unittest.TestCase):
    def test_legacy_imports_are_adapters_to_canonical_implementations(self):
        sys.path.insert(0, str(DEVICE_DIR))
        self.addCleanup(sys.path.remove, str(DEVICE_DIR))
        self.assertIs(importlib.import_module('face_database').FaceDatabase, FaceDatabase)
        self.assertIs(importlib.import_module('hybrid_gallery').gallery, gallery)
        self.assertIs(importlib.import_module('hybrid_server').create_app, create_app)
        self.assertEqual(importlib.import_module('camera_viewer').PAGE, PAGE)
        self.assertEqual(FACES_PATH, DEVICE_DIR / 'faces.json')

    def test_old_scripts_work_outside_project_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            for script in ['hybrid_server.py', 'camera_viewer.py']:
                with self.subTest(script=script):
                    result = subprocess.run([sys.executable, str(DEVICE_DIR / script), '--help'],
                                            cwd=directory, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn('--database', result.stdout)


class LauncherTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copy2(PROJECT_ROOT / 'run-local.sh', self.root / 'run-local.sh')
        (self.root / '.env').write_text('LAUNCHER_TEST=1\n')
        self.executable('.venv/bin/python', '#!/bin/sh\nprintf "%s\\n" "$@"\n')
        self.env = os.environ.copy()
        self.env.pop('IDF_PYTHON_ENV_PATH', None)

    def executable(self, path, content):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        target.chmod(0o755)
        return target

    def run_launcher(self, *args):
        return subprocess.run(['bash', str(self.root / 'run-local.sh'), *args], cwd='/tmp',
                              env=self.env, capture_output=True, text=True)

    def test_host_commands_use_packages_and_forward_arguments(self):
        for command, module in [('api', 'host.api'), ('viewer', 'host.viewer'), ('web', 'host.web')]:
            result = self.run_launcher(command, '--help')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), ['-m', module, '--help'])

    def test_firmware_uses_installed_idf_environment(self):
        env_dir = '.tools/espressif/python_env/idf6.1_py3.12_env'
        self.executable(env_dir + '/bin/python', '#!/bin/sh\nexit 0\n')
        self.executable(env_dir + '/bin/activate', 'export TEST_IDF_ACTIVE=1\n')
        self.executable('.tools/esp-idf/export.sh', 'export PATH="$PWD/.tools/esp-idf/bin:$PATH"\n')
        self.executable('.tools/esp-idf/bin/idf.py',
                        '#!/bin/sh\nprintf "%s\\n" "$PWD" "$IDF_PYTHON_ENV_PATH" "$TEST_IDF_ACTIVE" "$@"\n')
        (self.root / 'esp32s3-firmware').mkdir()
        result = self.run_launcher('firmware', 'build')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [str(self.root / 'esp32s3-firmware'),
                         str(self.root / env_dir), '1', 'build'])

    def test_missing_configuration_fails_before_launch(self):
        (self.root / '.env').unlink()
        result = self.run_launcher('api')
        self.assertEqual(result.returncode, 1)
        self.assertIn('Create .env', result.stderr)
