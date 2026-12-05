# AutoStartup

让 Mac 自动运行你自己的启动任务。

## 痛点

- **新增任务麻烦**

  每加一个想自动运行的脚本都得单独配置一个启动任务。
- **修改时间麻烦**

  想改运行时间还得去系统里找当初配置的启动任务。
- **更新脚本麻烦**

  如果启动任务里保存的是安装时的代码就得在改完脚本后重新安装。忘了装就会继续跑旧版。

## 使用

1. **安装工具**

   ```sh
   git clone https://github.com/Norcy/AutoStartup.git
   cd AutoStartup
   ./autostartup install
   ```

2. **添加任务**

   直接填脚本的绝对路径。只有 macOS 拒绝后台读取时才需要授权脚本所在的目录。

   ```sh
   ./autostartup add /path/to/my-task.py
   ```

   任务默认在登录时运行。想每天早上 9 点运行就加 `--daily 09:00`。

3. **查看任务**

   ```sh
   ./autostartup list
   ```
