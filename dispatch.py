import argparse
from datetime import datetime, time as wall_time
import fcntl
import json
import logging
import os
import plistlib
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile

SCRIPT_SUFFIXES = ('.py', '.zsh', '')
LABEL = 'com.norcy.AutoStartup'
CONFIGURATION = Path.home() / 'Library/LaunchAgents' / f'{LABEL}.plist'
TASK_LABEL_PREFIX = f'{LABEL}.task.'
STORAGE = Path.home() / 'Library/Application Support/AutoStartup'
READER = Path.home() / 'Applications/AutoStartup Folder Reader.app/Contents/MacOS/FolderReader'
TASK_LOCATION = STORAGE / 'task-location.json'
PERSONAL_TASKS = STORAGE / 'tasks.json'
LINKS = STORAGE / 'links.json'
SETTINGS = STORAGE / 'settings.json'
SCRIPT_READER = Path.home() / 'Applications/AutoStartup Script Reader.app/Contents/MacOS/ScriptReader'


def write_file(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temporary.write(data)
    try:
        os.replace(temporary.name, path)
    finally:
        Path(temporary.name).unlink(missing_ok=True)


def configured_arguments():
    if SETTINGS.is_file():
        return json.loads(SETTINGS.read_bytes())
    if CONFIGURATION.is_file():
        # 旧版本把清单参数放在常驻进程的启动配置里。迁移前仍要读取原配置。
        return plistlib.loads(CONFIGURATION.read_bytes())['ProgramArguments'][2:]
    return []


def read_source(reader, path):
    result = subprocess.run([reader, '--read', path], capture_output=True, timeout=15)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.decode(errors='replace').strip())
    return result.stdout


def read_file(reader, name):
    path = Path(name)
    if not path.is_absolute():
        return read_source(reader, name)

    try:
        return path.read_bytes()
    except PermissionError:
        if not SCRIPT_READER.is_file():
            raise
        result = subprocess.run([SCRIPT_READER, '--read', name], capture_output=True, timeout=15)
        detail = result.stderr.decode(errors='replace').strip()
        if result.returncode == os.EX_NOPERM:
            raise PermissionError(detail)
        if result.returncode != 0:
            raise RuntimeError(detail)
        return result.stdout


def load_tasks(reader, manifest, script_root=None):
    tasks = parse_tasks(read_file(reader, manifest))
    if script_root is not None:
        for task in tasks.values():
            if 'script' in task:
                # 仓库清单保留可移植的路径。后台从安装时指定的仓库目录读取源文件。
                task['script'] = str(script_root / task['script'])
    return tasks


def linked_manifests():
    return json.loads(LINKS.read_bytes()) if LINKS.is_file() else {}


def load_all_tasks(reader, manifest, script_root=None, *, links=None):
    tasks = load_tasks(reader, manifest, script_root)
    main = script_root / manifest if script_root is not None else Path(manifest)
    for name, root in (linked_manifests() if links is None else links).items():
        if Path(name) == main:
            continue
        try:
            linked = load_tasks(reader, name, Path(root))
            duplicate = tasks.keys() & linked.keys()
            if duplicate:
                raise ValueError(f'Duplicate tasks: {", ".join(sorted(duplicate))}')
            tasks.update(linked)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            if links is not None:
                raise
            # 一个项目的清单暂时不可读时，其他清单仍要按时执行。
            logging.error('Cannot load task list %s: %s', name, error)
    return tasks


def parse_tasks(data):
    tasks = json.loads(data)
    if not isinstance(tasks, dict):
        raise ValueError('The task list must be a JSON object')
    for name, task in tasks.items():
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', name) or not isinstance(task, dict):
            raise ValueError(f'Invalid task: {name}')
        app = task.get('app')
        script = task.get('script')
        if ('app' in task) == ('script' in task):
            raise ValueError(f'{name}: specify either app or script')
        if 'app' in task:
            if not isinstance(app, str) or '/' in app or not app.endswith('.app'):
                raise ValueError(f'{name}: app must be an installed .app name')
        if 'script' in task:
            if not isinstance(script, str):
                raise ValueError(f'{name}: script must be a Python or Zsh file path')
            path = PurePosixPath(script)
            if '..' in path.parts or path.suffix not in SCRIPT_SUFFIXES:
                raise ValueError(f'{name}: script must be a Python or Zsh file path')
        daily = task.get('daily')
        if daily is not None:
            if not isinstance(daily, str) or not re.fullmatch(r'[0-9]{2}:[0-9]{2}', daily):
                raise ValueError(f'{name}: daily must be HH:MM')
            task['daily'] = wall_time.fromisoformat(daily)
        on_start = task.get('on_start', False)
        interval = task.get('interval')
        if 'interval' in task and (type(interval) is not int or interval < 1 or daily is not None or on_start):
            raise ValueError(f'{name}: interval must be a positive number of seconds without daily or on_start')
        if not isinstance(on_start, bool) or (daily is None and not on_start and interval is None):
            raise ValueError(f'{name}: specify interval, daily or set on_start to true')
        arguments = task.get('arguments', [])
        if not isinstance(arguments, list) or not all(isinstance(value, str) and '\0' not in value for value in arguments):
            raise ValueError(f'{name}: arguments must be a list of strings')
        if 'app' in task and arguments:
            raise ValueError(f'{name}: arguments are only supported for scripts')
        environment = task.get('environment', {})
        if not isinstance(environment, dict) or not all(
            key and '=' not in key and '\0' not in key and isinstance(value, str) and '\0' not in value
            for key, value in environment.items()
        ):
            raise ValueError(f'{name}: environment must map variable names to strings')
        if 'app' in task and environment:
            raise ValueError(f'{name}: environment is only supported for scripts')
    return tasks


def script_command(path, source, arguments, *, validate=False):
    if Path(path).suffix == '.py':
        if validate:
            compile(source, path, 'exec')
        return ['/usr/bin/python3', '-', *arguments]
    if not source.startswith(b'#!/bin/zsh\n'):
        raise ValueError(f'{path}: Zsh scripts must start with #!/bin/zsh')
    if validate:
        subprocess.run(['/bin/zsh', '-n'], input=source, check=True, timeout=15)
    # 通过标准输入执行，让后台沿用项目目录的读取授权。
    return ['/bin/zsh', '-s', '--', *arguments]

def installed_app(name):
    for directory in (Path.home() / 'Applications', Path('/Applications')):
        app = directory / name
        if (app / 'Contents/Info.plist').is_file():
            return app
    raise FileNotFoundError(f'App is not installed: {name}')


def run_task(reader, storage, name, task, schedule=None):
    with (storage / f'{name}.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if 'interval' not in task:
                logging.info('%s already running', name)
            return 1
        if schedule is not None and not claim_trigger(storage, name, schedule):
            return 0

        with (storage / f'{name}.log').open('ab', buffering=0) as log:
            # 秒级任务只有异常才写调度日志，避免正常执行占满日志。
            if 'interval' not in task:
                logging.info('%s started', name)
            try:
                if 'app' in task:
                    result = subprocess.run(
                        ['/usr/bin/open', '-g', '-a', installed_app(task['app'])],
                        stdout=log, stderr=log, timeout=15,
                    )
                else:
                    source = read_file(reader, task['script'])
                    result = subprocess.run(
                        script_command(task['script'], source, task.get('arguments', [])),
                        input=source, stdout=log, stderr=log, timeout=180,
                        env={**os.environ, **task.get('environment', {})},
                    )
            except (OSError, RuntimeError, subprocess.TimeoutExpired, ValueError) as error:
                logging.error('%s failed: %s', name, error)
                return 1

        if result.returncode != 0:
            logging.error('%s exited with code %d; see %s.log', name, result.returncode, name)
        elif 'interval' not in task:
            logging.info('%s succeeded', name)
        return result.returncode


def due_tasks(tasks, state, now, session):
    today = now.date().isoformat()
    for name, task in tasks.items():
        previous = state.get(name, {})
        daily = task.get('daily')
        # 错过定时点时只补当天的任务，避免唤醒后重复执行前几天的操作。
        daily_due = daily is not None and now.time() >= daily and previous.get('date') != today
        login_due = task.get('on_start', False) and previous.get('session') != session
        if daily_due or login_due:
            attempted = dict(previous)
            if daily_due:
                attempted['date'] = today
            if login_due:
                attempted['session'] = session
            yield name, task, attempted


def login_session():
    domain = subprocess.check_output(['/bin/launchctl', 'print', f'gui/{os.getuid()}'], text=True)
    audit_session = re.search(r'^\s*asid = (\d+)$', domain, re.M)
    if audit_session is None:
        raise RuntimeError('Cannot determine the current macOS login session')
    boot = subprocess.check_output(['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid'], text=True).strip()
    return f'{boot}/{audit_session[1]}'


def claim_trigger(storage, name, schedule):
    session = login_session() if schedule['on_start'] else None
    state_path = storage / 'schedule.json'
    with (storage / '.schedule.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = json.loads(state_path.read_bytes()) if state_path.is_file() else {}
        due = next(due_tasks({name: schedule}, state, datetime.now(), session), None)
        if due is None:
            return False
        # 同一任务可能同时收到登录和定时触发。记录本轮尝试再运行可避免重复执行。
        state[name] = due[2]
        write_file(state_path, json.dumps(state).encode())
        return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--reader', type=Path, default=READER)
    parser.add_argument('--manifest', default='tasks.json')
    parser.add_argument('--script-root', type=Path, help='resolve relative script paths from this folder')
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--run')
    action.add_argument('--trigger')
    action.add_argument('--probe')
    parser.add_argument('--on-start', action='store_true')
    parser.add_argument('--daily', type=wall_time.fromisoformat)
    arguments = parser.parse_args()
    if arguments.probe:
        try:
            data = read_file(arguments.reader, arguments.probe)
            if Path(arguments.probe).suffix == '.json':
                parse_tasks(data)
            else:
                script_command(arguments.probe, data, [], validate=True)
        except PermissionError as error:
            print(error, file=sys.stderr)
            return os.EX_NOPERM
        return 0

    os.umask(0o077)
    STORAGE.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
        handlers=[logging.FileHandler(STORAGE / 'dispatch.log'), logging.StreamHandler()],
    )
    script_root = arguments.script_root
    if script_root is not None:
        script_root = script_root.expanduser().resolve(strict=True)
    links = linked_manifests() if arguments.check else None
    tasks = load_all_tasks(arguments.reader, arguments.manifest, script_root, links=links)
    if arguments.check:
        for name, task in tasks.items():
            if 'app' in task:
                installed_app(task['app'])
            else:
                script = task['script']
                script_command(script, read_file(arguments.reader, script), task.get('arguments', []), validate=True)
            logging.info('%s validated', name)
        return 0
    name = arguments.run or arguments.trigger
    if name not in tasks:
        raise ValueError(f'Task does not exist: {name}')
    schedule = None
    if arguments.trigger:
        schedule = {'on_start': arguments.on_start, 'daily': arguments.daily}
    return run_task(arguments.reader, STORAGE, name, tasks[name], schedule)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, SyntaxError, subprocess.SubprocessError) as error:
        logging.error('%s', error)
        sys.exit(1)
