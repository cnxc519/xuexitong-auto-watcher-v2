#Requires AutoHotkey v1.1.33+
#NoEnv
#SingleInstance Force

F9 & a::
    watcherPython := A_ScriptDir "\.venv\Scripts\pythonw.exe"
    if !FileExist(watcherPython)
        watcherPython := "pythonw.exe"
    Run, "%watcherPython%" "%A_ScriptDir%\launch.py", %A_ScriptDir%, UseErrorLevel
    if ErrorLevel
        MsgBox, 16, Xuexitong Auto Watcher, Could not start Python. See README.md for setup.
    KeyWait, a
return

$F9::SendInput, {F9}
