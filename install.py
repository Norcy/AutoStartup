import argparse
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys

from dispatch import PERSONAL_TASKS, READER, STORAGE, TASK_LOCATION, write_file

LABEL = 'com.norcy.AutoStartup'
LAUNCHCTL = '/bin/launchctl'


parser = argparse.ArgumentParser()
parser.add_argument('--manifest', default='tasks.json', help='path relative to the authorized task folder')
parser.add_argument('--script-root', type=Path, help='resolve relative script paths from this folder')
parser.add_argument('--prepare', action='store_true', help='authorize and validate without registering the LaunchAgent')
parser.add_argument('--authorize', action='store_true', help='choose the task folder again')
parser.add_argument('--quick-start', action='store_true', help='install with a local task list')
args = parser.parse_args()

os.umask(0o077)
source = Path(__file__).resolve().parent
domain = f'gui/{os.getuid()}'
job = f'{domain}/{LABEL}'
agents = Path.home() / 'Library/LaunchAgents'
configuration = agents / f'{LABEL}.plist'
subprocess.run([LAUNCHCTL, 'print', domain], stdout=subprocess.DEVNULL, check=True)

selected_folder = None
if args.quick_start:
    if configuration.exists():
        sys.exit('AutoStartup 已安装。')
    STORAGE.mkdir(parents=True, exist_ok=True)
    try:
        with PERSONAL_TASKS.open('x') as manifest:
            manifest.write('{}\n')
    except FileExistsError:
        # 继续未完成的安装时，保留用户已添加的任务。
        pass
    args.manifest = str(PERSONAL_TASKS)
else:
    if not READER.is_file():
        app = READER.parents[2]
        subprocess.run(['/bin/bash', str(source / 'build-reader.sh'), str(app)], check=True)
        args.authorize = True
    if args.authorize:
        result = subprocess.run(
            [str(READER), '--authorize', args.manifest], check=True, text=True, stdout=subprocess.PIPE,
        )
        if result.stdout.strip():
            selected_folder = Path(result.stdout.strip())

python = '/usr/bin/python3'
dispatcher_args = ['--manifest', args.manifest]
if args.script_root is not None:
    dispatcher_args.extend(['--script-root', str(args.script_root.expanduser().resolve(strict=True))])
subprocess.run([python, str(source / 'dispatch.py'), *dispatcher_args, '--check'], check=True)

if args.prepare:
    sys.exit(0)

STORAGE.mkdir(parents=True, exist_ok=True)
agents.mkdir(parents=True, exist_ok=True)
installed = STORAGE / 'dispatch.py'
settings = plistlib.dumps({
    'Label': LABEL,
    'ProgramArguments': [python, str(installed), *dispatcher_args],
    'RunAtLoad': True,
    'KeepAlive': True,
    'StandardErrorPath': str(STORAGE / 'launchd.log'),
})
previous = {path: path.read_bytes() if path.exists() else None for path in (installed, configuration)}
loaded = subprocess.run([LAUNCHCTL, 'print', job], capture_output=True).returncode == 0
if loaded:
    subprocess.run([LAUNCHCTL, 'bootout', job], check=True)
try:
    write_file(installed, (source / 'dispatch.py').read_bytes())
    write_file(configuration, settings)
    subprocess.run([LAUNCHCTL, 'bootstrap', domain, str(configuration)], check=True)
except (OSError, subprocess.CalledProcessError):
    for path, data in previous.items():
        if data is None:
            path.unlink(missing_ok=True)
        else:
            write_file(path, data)
    if loaded:
        subprocess.run([LAUNCHCTL, 'bootstrap', domain, str(configuration)], check=True)
    raise
if selected_folder is not None:
    location = {'folder': str(selected_folder), 'manifest': args.manifest}
    write_file(TASK_LOCATION, json.dumps(location).encode())
print(f'AutoStartup installed. Logs: {STORAGE}')
