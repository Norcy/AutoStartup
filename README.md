# AutoStartup

让 Mac 登录后自动运行你自己的任务。只安装一次，以后都在同一个目录添加和修改任务。

1. [下载 AutoStartup](https://github.com/Norcy/AutoStartup/archive/refs/heads/main.zip)，解压后双击 **install.command**，在弹窗里允许读取任务文件夹。
2. 安装会打开任务文件夹。把脚本放进去，再在 `tasks.json` 里登记：

   ```json
   {
     "my-task": {"script": "my-task.py", "on_start": true}
   }
   ```

下次登录就会运行。也可以把 `"on_start": true` 换成 `"daily": "09:00"`，每天定时运行。
