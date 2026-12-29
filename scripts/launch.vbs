Option Explicit
Dim shell, fso, scriptDir, root, command, status
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
root = fso.GetParentFolderName(scriptDir)
shell.CurrentDirectory = root
command = Chr(34) & shell.ExpandEnvironmentStrings("%SystemRoot%") & "\System32\WindowsPowerShell\v1.0\powershell.exe" & Chr(34) & " -NoLogo -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File " & Chr(34) & fso.BuildPath(scriptDir, "start.ps1") & Chr(34)
status = shell.Run(command, 0, True)
If status <> 0 Then
    MsgBox "ReznyaBot: " & status & vbCrLf & root & "\logs\launcher.log" & vbCrLf & "START.bat", 16, "ReznyaBot"
End If
