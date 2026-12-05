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
args = parser.parse_args()

os.umask(0o077)
source = Path(__file__).resolve().parent
domain = f'gui/{os.getuid()}'
job = f'{domain}/{LABEL}'
subprocess.run([LAUNCHCTL, 'print', domain], stdout=subprocess.DEVNULL, check=True)

if not READER.is_file():
    app = READER.parents[2]
    subprocess.run(['/bin/bash', str(source / 'build-reader.sh'), str(app)], check=True)
    args.authorize = True
if args.authorize:
    subprocess.run([str(READER), '--authorize', args.manifest], check=True)

python = '/usr/bin/python3'
subprocess.run([python, str(source / 'dispatch.py'), '--manifest', args.manifest, '--check'], check=True)

if args.prepare:
    sys.exit(0)

STORAGE.mkdir(parents=True, exist_ok=True)
agents = Path.home() / 'Library/LaunchAgents'
agents.mkdir(parents=True, exist_ok=True)
configuration = agents / f'{LABEL}.plist'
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
