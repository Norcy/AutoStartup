# AutoStartup

轻量级的统一管理你所有自定义启动任务的小工具。

## 痛点

- **新增任务麻烦**

  每加一个想自动运行的脚本都得单独配置一个启动任务。
- **修改时间麻烦**

  想改运行时间还得去系统里找当初配置的启动任务。
- **更新脚本麻烦**

  如果启动任务里保存的是安装时的代码就得在改完脚本后重新安装。忘了装就会继续跑旧版。

## 功能

- **启动只配一次**

  安装一次 AutoStartup。以后登记脚本路径就能统一管理。运行时间由 macOS 调度。

- **时间一处修改**

  在任务清单里改时间。执行 `./autostartup apply` 即可生效。

- **脚本改完就能用**

  AutoStartup 每次都从你指定的路径读取脚本。改完代码后下次运行就会用新版。无需重新安装。

## 使用

1. **安装工具**

   ```sh
   git clone https://github.com/Norcy/AutoStartup.git
   cd AutoStartup
   ./autostartup install
   ```

2. **添加任务**

   直接填脚本的绝对路径。只有 macOS 拒绝后台读取时才需要授权。可以一次授权整个项目目录。

   ```sh
   ./autostartup add /path/to/my-task.py
   ./autostartup apply
   ```

   任务默认在登录时运行。想每天早上 9 点运行就加 `--daily 09:00`。

3. **查看任务**

   ```sh
   ./autostartup list
   ```

## 接入项目

已有任务清单时直接登记。以后增删任务或修改时间后再次执行 `./autostartup apply`。

```sh
./autostartup link /path/to/project/tasks.json
./autostartup apply
```

脚本路径默认相对于清单所在目录。清单放在子目录时可以用 `--root` 指定项目根目录。任务名称不能和已登记的任务重复。

任务清单可用 `"interval": 5` 指定每 5 秒运行，登记后也会立即运行一次。此类任务单独设置间隔。Zsh 脚本首行使用 `#!/bin/zsh`，可用 `arguments` 传入参数。
