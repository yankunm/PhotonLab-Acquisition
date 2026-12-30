import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import venv
import zipfile
from pathlib import Path


class InstallationTests(unittest.TestCase):
    def test_isolated_python_environment_and_offline_gui_startup(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            environment = root / 'isolated-environment'
            venv.EnvBuilder(with_pip=False, system_site_packages=True).create(environment)
            python = environment / 'Scripts/python.exe'
            result = subprocess.run([str(python), 'doctor.py', '--gui-smoke'],
                                    cwd=Path(__file__).parents[1], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertTrue(report['ok'])
            self.assertIn('no workers', report['startup'])
            self.assertFalse((root / '.photonlab').exists())

    def updater(self, corrupt=False, traversal=False, twice=False):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / 'fixture.zip'
            name = 'PhotonLab-Acquisition-v0.5-dev.zip'
            with zipfile.ZipFile(archive, 'w') as bundle:
                bundle.writestr('PhotonLab-Acquisition-v0.5-dev/Acquisition/main.py', '# Synthetic installer fixture only\n')
                if traversal:
                    bundle.writestr('../outside.txt', 'must never extract')
            checksum = root / 'fixture-checksum.txt'
            checksum.write_text(('0' * 64 if corrupt else hashlib.sha256(archive.read_bytes()).hexdigest()) + '  ' + name)
            target = root / 'releases'
            target.mkdir()
            old = target / 'v0.3-dev'
            old.mkdir()
            (old / 'preserve.txt').write_text('old version')
            script = root / 'mock-network.ps1'
            installer = Path(__file__).parents[1] / 'update.ps1'
            def quote(path):
                return str(path).replace("'", "''")
            script.write_text(f"""$ErrorActionPreference = 'Stop'
function Invoke-RestMethod {{
    param($Uri)
    return [pscustomobject]@{{tag_name='v0.5-dev';draft=$false;assets=@(
        [pscustomobject]@{{name='{name}';browser_download_url='https://github.com/yankunm/PhotonLab-Acquisition/releases/download/v0.5-dev/{name}'}},
        [pscustomobject]@{{name='SHA256SUMS.txt';browser_download_url='https://github.com/yankunm/PhotonLab-Acquisition/releases/download/v0.5-dev/SHA256SUMS.txt'}})}}
}}
function Invoke-WebRequest {{
    param([switch]$UseBasicParsing,$Uri,$OutFile)
    if ($Uri.EndsWith('SHA256SUMS.txt')) {{ Copy-Item -LiteralPath '{quote(checksum)}' -Destination $OutFile }}
    else {{ Copy-Item -LiteralPath '{quote(archive)}' -Destination $OutFile }}
}}
& '{quote(installer)}' -Version v0.5-dev -ReleaseRoot '{quote(target)}'
""" + (f"& '{quote(installer)}' -Version v0.5-dev -ReleaseRoot '{quote(target)}'\n" if twice else ''), encoding='utf-8-sig')
            result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(script)],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual((old / 'preserve.txt').read_text(), 'old version')
            self.assertFalse((root / 'outside.txt').exists())
            return result, (target / 'v0.5-dev/Acquisition/main.py').exists()

    def test_offline_updater_installs_alongside_and_rejects_overwrite(self):
        result, installed = self.updater()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(installed)
        result, installed = self.updater(twice=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(installed)

    def test_updater_rejects_bad_checksum_before_install(self):
        result, installed = self.updater(corrupt=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(installed)
        self.assertIn('checksum mismatch', result.stderr)

    def test_updater_rejects_archive_path_escape(self):
        result, installed = self.updater(traversal=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(installed)
        self.assertIn('escapes', result.stderr)

    def test_real_shortcut_creation_in_temporary_folder_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as temporary:
            script = Path(__file__).parents[1] / 'create-shortcut.ps1'
            command = ['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(script), '-DesktopPath', temporary]
            result = subprocess.run(command, capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            shortcut = Path(temporary) / 'PhotonLab Acquisition v0.5-dev.lnk'
            self.assertTrue(shortcut.is_file())
            before = shortcut.read_bytes()
            result = subprocess.run(command, capture_output=True, text=True, timeout=20)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(shortcut.read_bytes(), before)
