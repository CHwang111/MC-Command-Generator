On Error Resume Next
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
exePath = scriptDir & "\yijianzhiling\yijianzhiling.exe"

If Not fso.FileExists(exePath) Then
    MsgBox "Not found: " & exePath, vbCritical, "Error"
    WScript.Quit
End If

desktop = shell.SpecialFolders("Desktop")
lnkPath = desktop & "\Ò»¼üÖ¸Áî.lnk"

Set shortcut = shell.CreateShortcut(lnkPath)
shortcut.TargetPath = exePath
shortcut.WorkingDirectory = scriptDir & "\yijianzhiling"
shortcut.Description = "MC Command"
shortcut.IconLocation = exePath & ",0"
shortcut.Save

If Err.Number <> 0 Then
    MsgBox "Failed: " & Err.Description, vbCritical, "Error"
Else
    MsgBox "Done!", vbInformation, "OK"
End If
