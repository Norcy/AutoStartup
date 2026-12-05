import argparse
import os
from pathlib import Path
import plistlib
import subprocess
import sys
from tempfile import NamedTemporaryFile

from dispatch import READER, STORAGE

LABEL = 'com.norcy.AutoStartup'
LAUNCHCTL = '/bin/launchctl'


def write_file(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temporary.write(data)
    try:
        os.replace(temporary.name, path)
    finally:
        Path(temporary.name).unlink(missing_ok=True)


parser = argparse.ArgumentParser()
parser.add_argument('--manifest', default='tasks.json', help='path relative to the authorized task folder')
parser.add_argument('--prepare', action='store_true', help='authorize and validate without registering the LaunchAgent')
parser.add_argument('--authorize', action='store_true', help='choose the task folder again')
parser.add_argument('--quick-start', action='store_true', help='create a task folder for first-time setup')
args = parser.parse_args()

os.umask(0o077)
source = Path(__file__).resolve().parent
domain = f'gui/{os.getuid()}'
job = f'{domain}/{LABEL}'
agents = Path.home() / 'Library/LaunchAgents'
configuration = agents / f'{LABEL}.plist'
subprocess.run([LAUNCHCTL, 'print', domain], stdout=subprocess.DEVNULL, check=True)

task_folder = None
if args.quick_start:
    if configuration.exists():
        sys.exit('AutoStartup 已安装。请在现有任务目录添加任务。')
    task_folder = Path.home() / 'AutoStartup Tasks'
    task_folder.mkdir(exist_ok=True)
    try:
        with (task_folder / 'tasks.json').open('x') as manifest:
            manifest.write('{}\n')
    except FileExistsError:
        # 上次关闭授权窗口后可能已留下任务清单，继续安装时保留用户的编辑。
        pass
    args.authorize = True

if args.quick_start or not READER.is_file():
    app = READER.parents[2]
    subprocess.run(['/bin/bash', str(source / 'build-reader.sh'), str(app)], check=True)
    args.authorize = True
if args.authorize:
    result = subprocess.run(
        [str(READER), '--authorize', args.manifest], cwd=task_folder, check=True,
        text=True, stdout=subprocess.PIPE,
    )
    if args.quick_start:
        task_folder = Path(result.stdout.strip())

python = '/usr/bin/python3'
subprocess.run([python, str(source / 'dispatch.py'), '--manifest', args.manifest, '--check'], check=True)

if args.prepare:
    sys.exit(0)

STORAGE.mkdir(parents=True, exist_ok=True)
agents.mkdir(parents=True, exist_ok=True)
installed = STORAGE / 'dispatch.py'
settings = plistlib.dumps({
    'Label': LABEL,
    'ProgramArguments': [python, str(installed), '--manifest', args.manifest],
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
print(f'AutoStartup installed. Logs: {STORAGE}')
if task_folder is not None:
    subprocess.run(['/usr/bin/open', str(task_folder)], check=True)
