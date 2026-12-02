Option Explicit
Dim fso, shell, here, py
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
here = fso.GetParentFolderName(WScript.ScriptFullName)

py = here & "\chord_mini.py"
If Not fso.FileExists(py) Then
  MsgBox "chord_mini.py not found next to this script.", 48, "Chord Mini"
  WScript.Quit 1
End If

shell.CurrentDirectory = here
On Error Resume Next
shell.Run "pythonw.exe """ & py & """", 0, False
If Err.Number <> 0 Then
  Err.Clear
  shell.Run "python.exe """ & py & """", 0, False
End If
On Error GoTo 0
