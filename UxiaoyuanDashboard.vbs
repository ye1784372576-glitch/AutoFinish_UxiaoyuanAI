' UxiaoyuanDashboard.vbs —— 开机登录时静默启动 U校园看板（不弹窗、不依赖 DSH）
' 由 DSH 于 2026-10-26 创建；2026-12-03 路径迁移到 <REPO>\u校园刷课 后重写。
' 要停：任务管理器结束 pythonw.exe，或删掉 Startup 里的快捷方式。
Dim sh, fso, base, py, logdir
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = "<REPO>\u校园刷课\AutoFinish_UxiaoyuanAI"
py = base & "\.venv\Scripts\pythonw.exe"
If Not fso.FileExists(py) Then WScript.Quit 1
sh.CurrentDirectory = base
logdir = base & "\accounts"
If Not fso.FolderExists(logdir) Then fso.CreateFolder(logdir)
sh.Run """" & py & """ -u -X utf8 dashboard.py --port 8777", 0, False