import json
import os
from pathlib import Path
import plistlib
import subprocess
from tempfile import TemporaryDirectory
import unittest


class CommandLineTests(unittest.TestCase):
    def test_add_and_list_use_selected_task_folder(self):
        cli = Path(__file__).resolve().parents[1] / 'autostartup'
        with TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / 'home'
            storage = home / 'Library/Application Support/AutoStartup'
            storage.mkdir(parents=True)
            folder = root / 'tasks'
            (folder / 'config').mkdir(parents=True)
            shortcut = root / 'shortcut'
            shortcut.symlink_to(folder, target_is_directory=True)
            manifest = folder / 'config/tasks.json'
            manifest.write_text('{}\n')
            (storage / 'task-location.json').write_text(json.dumps({
                'folder': str(shortcut), 'manifest': 'config/tasks.json',
            }))
            (folder / 'hello.py').write_text('pass\n')
            env = {**os.environ, 'HOME': str(home)}

            added = subprocess.run(
                [cli, 'add', 'hello.py', '--daily', '09:00'], env=env, capture_output=True, text=True,
            )
            self.assertEqual(added.returncode, 0, added.stderr)
            self.assertEqual(json.loads(manifest.read_text()), {'hello': {'script': 'hello.py', 'daily': '09:00'}})
            listed = subprocess.run([cli, 'list'], env=env, capture_output=True, text=True, check=True)
            self.assertRegex(listed.stdout, r'hello +每天 09:00 +hello\.py')

    def test_add_zsh_in_selected_folder(self):
        cli = Path(__file__).resolve().parents[1] / 'autostartup'
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            manifest = folder / 'tasks.json'
            manifest.write_text('{}')
            for filename in ('reverse', 'hello.zsh'):
                (folder / filename).write_text('#!/bin/zsh\nprint ok\n')
                subprocess.run(
                    [cli, '--folder', folder, 'add', filename], check=True, capture_output=True,
                    env={**os.environ, 'HOME': directory},
                )
            self.assertEqual(set(json.loads(manifest.read_text())), {'reverse', 'hello'})

    def test_list_uses_the_installed_repository_manifest(self):
        cli = Path(__file__).resolve().parents[1] / 'autostartup'
        with TemporaryDirectory() as directory:
            home = Path(directory)
            config = home / 'Library/LaunchAgents/com.norcy.AutoStartup.plist'
            config.parent.mkdir(parents=True)
            config.write_bytes(plistlib.dumps({
                'ProgramArguments': ['/usr/bin/python3', 'dispatch.py', '--manifest', 'project/tasks.json'],
            }))
            stale = home / 'Library/Application Support/AutoStartup/tasks.json'
            stale.parent.mkdir(parents=True)
            stale.write_text('{}')
            reader = home / 'Applications/AutoStartup Folder Reader.app/Contents/MacOS/FolderReader'
            reader.parent.mkdir(parents=True)
            reader.write_text(
                '#!/bin/sh\ntest "$2" = project/tasks.json || exit 1\n'
                "printf '%s\\n' '{\"ipv6\":{\"script\":\"check.py\",\"daily\":\"04:30\"}}'\n"
            )
            reader.chmod(0o700)
            env = {**os.environ, 'HOME': str(home)}
            listed = subprocess.run([cli, 'list'], env=env, capture_output=True, text=True, check=True)
            self.assertRegex(listed.stdout, r'ipv6 +每天 04:30 +check\.py')
            self.assertIn('任务  运行时间    脚本 / 应用', listed.stdout)
