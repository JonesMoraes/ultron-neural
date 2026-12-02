Option Explicit
Dim shell, fs, env, command, status, quote, scriptPath
Set shell = CreateObject("WScript.Shell")
Set fs = CreateObject("Scripting.FileSystemObject")
Set env = shell.Environment("PROCESS")
shell.CurrentDirectory = fs.GetParentFolderName(WScript.ScriptFullName)
env("ULTRON_HIDDEN_LAUNCH") = "1"
scriptPath = fs.BuildPath(shell.CurrentDirectory, "INICIAR-ULTRON.cmd")
quote = Chr(34)
command = quote & env("ComSpec") & quote & " /d /s /c " & quote & quote & scriptPath & quote & " " & env("ULTRON_LAUNCH_ARGS") & quote
status = shell.Run(command, 0, True)
If status <> 0 Then MsgBox "Falha ao iniciar o ULTRON (codigo " & status & ").", vbExclamation, "ULTRON"
WScript.Quit status
