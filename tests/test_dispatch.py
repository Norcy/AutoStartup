from datetime import datetime, time
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import dispatch


class DispatchTests(unittest.TestCase):
    def test_login_and_daily_run_once_when_due_together(self):
        tasks = {'script': {'on_start': True, 'daily': time(4, 30)}}
        now = datetime(2026, 12, 5, 4, 45)
        first = list(dispatch.due_tasks(tasks, {}, now, 'login-a'))
        self.assertEqual(first, [('script', tasks['script'], {'date': '2026-12-05', 'session': 'login-a'})])
        state = {'script': first[0][2]}
        self.assertEqual(list(dispatch.due_tasks(tasks, state, now, 'login-a')), [])
        second = list(dispatch.due_tasks(tasks, state, now, 'login-b'))
        self.assertEqual(second[0][2], {'date': '2026-12-05', 'session': 'login-b'})

    def test_daily_catches_up_today_without_running_before_schedule(self):
        tasks = {'script': {'daily': time(4, 30)}}
        state = {'script': {'date': '2026-12-01'}}
        self.assertEqual(list(dispatch.due_tasks(tasks, state, datetime(2026, 12, 5, 4, 29), 'login-a')), [])
        caught_up = list(dispatch.due_tasks(tasks, state, datetime(2026, 12, 5, 10), 'login-a'))
        self.assertEqual(caught_up[0][2], {'date': '2026-12-05'})

    def test_app_leaves_launch_management_to_macos(self):
        with TemporaryDirectory() as temporary:
            app = Path(temporary) / 'Example.app'
            with patch.object(dispatch, 'installed_app', return_value=app), patch.object(
                dispatch.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0),
            ) as run:
                self.assertEqual(dispatch.run_task(None, Path(temporary), 'app', {'app': app.name}), 0)
                self.assertEqual(run.call_args.args[0], ['/usr/bin/open', '-g', '-a', app])

    def test_script_is_read_again_and_exit_code_is_preserved(self):
        with TemporaryDirectory() as temporary:
            storage = Path(temporary)
            task = {'script': 'work.py'}
            scripts = [b'print("first")', b'import sys\nprint("second")\nsys.exit(2)']
            with patch.object(dispatch, 'read_source', side_effect=scripts) as read:
                self.assertEqual(dispatch.run_task(None, storage, 'task', task), 0)
                with self.assertLogs(level='ERROR'):
                    self.assertEqual(dispatch.run_task(None, storage, 'task', task), 2)
                self.assertEqual(read.call_count, 2)
            self.assertEqual((storage / 'task.log').read_text(), 'first\nsecond\n')

    def test_repository_script_root_keeps_manifest_portable(self):
        data = json.dumps({
            'relative': {'script': 'checks/job.py', 'on_start': True},
            'absolute': {'script': '/other/job.py', 'on_start': True},
            'app': {'app': 'Example.app', 'on_start': True},
        }).encode()
        with patch.object(dispatch, 'read_source', return_value=data):
            legacy = dispatch.load_tasks(None, 'tasks.json')
            resolved = dispatch.load_tasks(None, 'tasks.json', Path('/project'))
        self.assertEqual(legacy['relative']['script'], 'checks/job.py')
        self.assertEqual(resolved['relative']['script'], '/project/checks/job.py')
        self.assertEqual(resolved['absolute'], legacy['absolute'])
        self.assertEqual(resolved['app'], legacy['app'])

    def test_linked_manifests_keep_existing_tasks_and_reject_duplicates(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            local = root / 'local.json'
            project = root / 'project.json'
            local.write_text(json.dumps({'local': {'script': 'local.py', 'on_start': True}}))
            project.write_text(json.dumps({'project': {'script': 'job.py', 'on_start': True}}))
            links = {str(project): str(root)}
            tasks = dispatch.load_all_tasks(None, str(local), links=links)
            self.assertEqual(set(tasks), {'local', 'project'})
            self.assertEqual(tasks['project']['script'], str(root / 'job.py'))
            project.write_text(json.dumps({'local': {'script': 'other.py', 'on_start': True}}))
            with self.assertRaisesRegex(ValueError, 'Duplicate tasks: local'):
                dispatch.load_all_tasks(None, str(local), links=links)
            with patch.object(dispatch, 'linked_manifests', return_value=links), self.assertLogs(level='ERROR'):
                tasks = dispatch.load_all_tasks(None, str(local))
            self.assertEqual(tasks['local']['script'], 'local.py')

    def test_periodic_zsh_script_receives_arguments(self):
        task = {'script': 'reverse', 'interval': 5, 'arguments': ['run-once']}
        parsed = dispatch.parse_tasks(json.dumps({'reverse': task}))
        self.assertEqual(parsed['reverse']['interval'], 5)
        with TemporaryDirectory() as temporary:
            storage = Path(temporary)
            with patch.object(dispatch, 'read_source', return_value=b'#!/bin/zsh\nprint -r -- "$1"'):
                for _ in range(2):
                    self.assertEqual(dispatch.run_task(None, storage, 'reverse', parsed['reverse']), 0)
            self.assertEqual((storage / 'reverse.log').read_text(), 'run-once\nrun-once\n')
            self.assertFalse((storage / 'schedule.json').exists())

    def test_invalid_periodic_configurations(self):
        for settings in ({'interval': 0}, {'interval': True}, {'interval': 5, 'on_start': True},
                         {'interval': 5, 'daily': '04:30'}, {'interval': 5, 'arguments': 'run-once'}):
            task = {'script': 'reverse', **settings}
            with self.assertRaises(ValueError):
                dispatch.parse_tasks(json.dumps({'reverse': task}))

    def test_invalid_app_or_script_path(self):
        for task in (
            {'app': '../Example.app'},
            {'script': '../work.py'},
            {'app': None, 'script': 'work.py'},
        ):
            task['on_start'] = True
            with patch.object(dispatch, 'read_source', return_value=json.dumps({'task': task}).encode()):
                with self.assertRaises(ValueError):
                    dispatch.load_tasks(None, 'tasks.json')
