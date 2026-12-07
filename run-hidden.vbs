' run-hidden.vbs - launch a command with NO visible window (for Task Scheduler).
'
' WHY THIS EXISTS
'   Windows 11 hands console programs to Windows Terminal. A scheduled task that
'   starts cmd.exe or python.exe directly pops a visible console window and
'   steals the foreground, which minimizes any exclusive-fullscreen game.
'   WScript.Shell.Run(cmd, 0, False) uses SW_HIDE, so no window is ever shown.
'
' USAGE
'   wscript.exe run-hidden.vbs "<exe-or-cmd>" ["<arg>" ...]
'   Example: wscript.exe run-hidden.vbs "<repo>\run_hang.cmd" student 90
'
' NOTES
'   - Arguments containing spaces are quoted automatically.
'   - Keep this file PURE ASCII. cscript/wscript read .vbs as ANSI/GBK;
'     UTF-8 Chinese comments get mangled and can swallow the next line of code
'     (seen 2026-11-02: "invalid procedure call or argument" pointing at sh.Run).
'   - Exit code 2 = bad usage (no arguments given).
Option Explicit
Dim sh, cmd, i, a
If WScript.Arguments.Count < 1 Then WScript.Quit 2
Set sh = CreateObject("WScript.Shell")
cmd = ""
For i = 0 To WScript.Arguments.Count - 1
    a = WScript.Arguments(i)
    If InStr(a, " ") > 0 Then a = """" & a & """"
    If i > 0 Then cmd = cmd & " "
    cmd = cmd & a
Next
sh.Run cmd, 0, False
