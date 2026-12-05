# AutoStartup

Mac 登录后自动打开 App、运行脚本，也能每天定时执行。只需安装一次，之后改任务清单即可。

## 安装

需要 Xcode 或其命令行工具。在仓库根目录运行：

```sh
/usr/bin/python3 install.py
```

首次选择存放 `tasks.json` 和脚本的目录，授予只读权限。想先试用，可加 `--manifest examples/tasks.json` 并选择本仓库根目录。

## 添加任务

在已授权目录中编辑 `tasks.json`：

```json
{
    "my-app": {"app": "My App.app", "on_start": true},
    "backup": {"script": "scripts/backup.py", "daily": "09:00"}
}
```

- `app` 填已安装的 App 名称，可放在用户或系统「应用程序」目录。
- `script` 填相对于任务目录的独立 Python 脚本路径，最长运行 3 分钟。
- `on_start` 每次登录运行一次。`daily` 按本地时间运行，错过当天的定时点会在唤醒或登录后补跑。

## 手动运行和日志

```sh
/usr/bin/python3 "$HOME/Library/Application Support/AutoStartup/dispatch.py" --run backup
```

如果安装时指定了 `--manifest`，手动运行时也传同一个值。日志在 `~/Library/Application Support/AutoStartup/`，调度记录看 `dispatch.log`，任务输出看同名日志。

停用自启时，执行 `launchctl bootout "gui/$(id -u)/com.norcy.AutoStartup"`，再移除 `~/Library/LaunchAgents/com.norcy.AutoStartup.plist`。
