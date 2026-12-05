import json
import os
from pathlib import Path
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
            self.assertIn('hello\t每天 09:00\thello.py', listed.stdout)
