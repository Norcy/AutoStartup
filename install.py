import argparse
from contextlib import ExitStack
import fcntl
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys

from dispatch import (
    CONFIGURATION, PERSONAL_TASKS, READER, SETTINGS, STORAGE, TASK_LABEL_PREFIX, TASK_LOCATION,
    configured_arguments, linked_manifests, load_all_tasks, write_file,
)

LAUNCHCTL = '/bin/launchctl'


def lock_tasks(stack, names, mode):
    for name in sorted(names):
        lock = stack.enter_context((STORAGE / f'{name}.lock').open('a'))
        try:
            fcntl.flock(lock, mode)
        except BlockingIOError:
            sys.exit(f'{name} 正在运行。等它执行完再应用配置。')


def apply_jobs(domain, args, tasks, source):
    installed = STORAGE / 'dispatch.py'
    wanted = {}
    for name, task in tasks.items():
        label = TASK_LABEL_PREFIX + name
        interval = task.get('interval')
        # 固定间隔交给 launchd，跳过会合并登录和每日触发的状态记录。
        action = '--run' if interval is not None else '--trigger'
        command = ['/usr/bin/python3', str(installed), *args, action, name]
        # 登录时也检查当天是否已过定时点，以便补跑当天错过的任务。
        job = {'Label': label, 'ProgramArguments': command, 'RunAtLoad': True,
               'StandardErrorPath': str(STORAGE / 'launchd.log')}
        if task.get('on_start'):
            command.append('--on-start')
        daily = task.get('daily')
        if daily is not None:
            command.extend(['--daily', daily.strftime('%H:%M')])
            job['StartCalendarInterval'] = {'Hour': daily.hour, 'Minute': daily.minute}
        if interval is not None:
            job['StartInterval'] = interval
            # launchd 默认限制两次启动至少间隔 10 秒，会拖慢 5 秒的端口转发任务。
            job['ThrottleInterval'] = interval
        wanted[CONFIGURATION.with_name(f'{label}.plist')] = plistlib.dumps(job)

    candidates = set(wanted) | set(CONFIGURATION.parent.glob(f'{TASK_LABEL_PREFIX}*.plist'))
    if CONFIGURATION.is_file():
        candidates.add(CONFIGURATION)
    previous = {path: path.read_bytes() if path.is_file() else None for path in candidates}
    loaded = {
        path for path in candidates
        if subprocess.run([LAUNCHCTL, 'print', f'{domain}/{path.stem}'], capture_output=True).returncode == 0
    }
    changed = sorted(
        path for path in candidates
        if wanted.get(path) != previous[path] or (path in wanted and path not in loaded)
    )
    names = {path.stem[len(TASK_LABEL_PREFIX):] for path in changed if path != CONFIGURATION}
    if CONFIGURATION in changed:
        names.update(tasks)
    previous[installed] = installed.read_bytes() if installed.is_file() else None
    previous[SETTINGS] = SETTINGS.read_bytes() if SETTINGS.is_file() else None
    stopped = []
    started = []
    written = []

    try:
        with ExitStack() as locks:
            lock_tasks(locks, names, fcntl.LOCK_EX | fcntl.LOCK_NB)
            for path in changed:
                if path in loaded:
                    subprocess.run([LAUNCHCTL, 'bootout', f'{domain}/{path.stem}'], check=True)
                    stopped.append(path)
            for path in changed:
                if path in wanted:
                    write_file(path, wanted[path])
                else:
                    path.unlink()
                written.append(path)
            for path, data in ((installed, source.read_bytes()), (SETTINGS, json.dumps(args).encode())):
                if previous[path] != data:
                    write_file(path, data)
                    written.append(path)

        for path in changed:
            if path in wanted:
                subprocess.run([LAUNCHCTL, 'bootstrap', domain, str(path)], check=True)
                started.append(path)
    except (OSError, subprocess.CalledProcessError):
        with ExitStack() as locks:
            # 回退前等已触发的任务退出，避免卸载时终止脚本。
            lock_tasks(locks, names, fcntl.LOCK_EX)
            for path in started:
                subprocess.run([LAUNCHCTL, 'bootout', f'{domain}/{path.stem}'], check=True)
            for path in reversed(written):
                if previous[path] is None:
                    path.unlink(missing_ok=True)
                else:
                    write_file(path, previous[path])
        for path in stopped:
            subprocess.run([LAUNCHCTL, 'bootstrap', domain, str(path)], check=True)
        raise

    return len(changed)


parser = argparse.ArgumentParser()
parser.add_argument('--manifest', default='tasks.json', help='path to the task list')
parser.add_argument('--script-root', type=Path, help='resolve relative script paths from this folder')
parser.add_argument('--prepare', action='store_true', help='authorize and validate without changing the jobs')
parser.add_argument('--authorize', action='store_true', help='choose the task folder again')
mode = parser.add_mutually_exclusive_group()
mode.add_argument('--quick-start', action='store_true', help='install with a local task list')
mode.add_argument('--apply', action='store_true', help='apply changes to installed tasks')
args = parser.parse_args()

os.umask(0o077)
source = Path(__file__).resolve().parent / 'dispatch.py'
domain = f'gui/{os.getuid()}'
subprocess.run([LAUNCHCTL, 'print', domain], stdout=subprocess.DEVNULL, check=True)

selected_folder = None
if args.apply:
    dispatcher_args = configured_arguments()
    if not dispatcher_args:
        sys.exit('请先运行 ./autostartup install。')
else:
    if args.quick_start:
        if configured_arguments():
            sys.exit('AutoStartup 已安装。运行 ./autostartup apply 更新启动任务。')
        STORAGE.mkdir(parents=True, exist_ok=True)
        try:
            with PERSONAL_TASKS.open('x') as manifest:
                manifest.write('{}\n')
        except FileExistsError:
            # 继续未完成的安装时，保留用户已添加的任务。
            pass
        args.manifest = str(PERSONAL_TASKS)
    elif not Path(args.manifest).is_absolute() or args.authorize:
        if not READER.is_file():
            app = READER.parents[2]
            subprocess.run(['/bin/bash', str(source.with_name('build-reader.sh')), str(app)], check=True)
            args.authorize = True
        if args.authorize:
            result = subprocess.run(
                [str(READER), '--authorize', args.manifest], check=True, text=True, stdout=subprocess.PIPE,
            )
            if result.stdout.strip():
                selected_folder = Path(result.stdout.strip())
    dispatcher_args = ['--manifest', args.manifest]
    if args.script_root is not None:
        dispatcher_args.extend(['--script-root', str(args.script_root.expanduser().resolve(strict=True))])

runtime = argparse.ArgumentParser(add_help=False)
runtime.add_argument('--manifest', required=True)
runtime.add_argument('--script-root', type=Path)
scope = runtime.parse_args(dispatcher_args)
subprocess.run(['/usr/bin/python3', str(source), *dispatcher_args, '--check'], check=True)
if args.prepare:
    sys.exit(0)

STORAGE.mkdir(parents=True, exist_ok=True)
CONFIGURATION.parent.mkdir(parents=True, exist_ok=True)
with (STORAGE / '.tasks-edit.lock').open('a') as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    tasks = load_all_tasks(READER, scope.manifest, scope.script_root, links=linked_manifests())
    changes = apply_jobs(domain, dispatcher_args, tasks, source)
    if selected_folder is not None:
        location = {'folder': str(selected_folder), 'manifest': scope.manifest}
        write_file(TASK_LOCATION, json.dumps(location).encode())
print(f'已应用 {len(tasks)} 项启动任务。更新 {changes} 份启动配置。')
