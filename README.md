# AutoStartup

Run apps and scripts when you log in to your Mac. One LaunchAgent reads your task list and runs each task independently.

## Install

You need macOS with Xcode or its Command Line Tools. From this repository, run the following and select the folder containing your `tasks.json` when asked:

```sh
/usr/bin/python3 install.py
```

To try the bundled example first, run `/usr/bin/python3 install.py --manifest examples/tasks.json` and select the root of this repository. Use `--authorize` to select a different task folder later. The folder reader keeps read-only access to the folder you choose. List only scripts you trust: AutoStartup runs them with your macOS user privileges.

## Configure tasks

Put `tasks.json` and your scripts in the folder you authorized. Use a unique lowercase task name for each entry.

```json
{
    "my-app": {"app": "My App.app", "on_start": true},
    "backup": {"script": "scripts/backup.py", "daily": "09:00"}
}
```

- `app` opens an installed app from `~/Applications` or `/Applications`.
- `script` runs a standalone Python file relative to the task folder. It is read for each run, passed to system Python over standard input, and has a three-minute timeout. To set variables for a script, add an `environment` object of string values.
- `on_start` runs once per current macOS login session. If you add a login task during that session, it is eligible on the next check.
- `daily` uses local time. AutoStartup runs today's missed job when the Mac wakes or you log in. You can combine both triggers. If they are due together, AutoStartup runs the task once.

AutoStartup checks the task list every 30 seconds. Edit the list or scripts without reinstalling.

## Run or inspect a task

```sh
/usr/bin/python3 "$HOME/Library/Application Support/AutoStartup/dispatch.py" --run backup
launchctl print "gui/$(id -u)/com.norcy.AutoStartup"
```

If you installed with a custom manifest path, pass the same `--manifest` option to `dispatch.py`. The task output lives in `~/Library/Application Support/AutoStartup/` as `<name>.log`. Check `dispatch.log` for scheduling and exit codes.

To stop AutoStartup and remove login startup, run `launchctl bootout "gui/$(id -u)/com.norcy.AutoStartup"` and remove `~/Library/LaunchAgents/com.norcy.AutoStartup.plist`. Your task folder is left in place.
