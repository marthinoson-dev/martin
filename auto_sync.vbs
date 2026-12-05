' Runs auto_sync.ps1 with no visible window (used by Task Scheduler)
Set fso = CreateObject("Scripting.FileSystemObject")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
cmd = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File """ & dir & "\auto_sync.ps1"""
CreateObject("WScript.Shell").Run cmd, 0, True
