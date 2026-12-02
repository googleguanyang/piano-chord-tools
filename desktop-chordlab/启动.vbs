Option Explicit
Dim sh, fso, base, nodeExe, i, cands, oExec, found
Set sh  = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)

If Not fso.FileExists(base & "\local-server.js") Then
  MsgBox "local-server.js not found in " & base, 16, "ChordLab"
  WScript.Quit 1
End If

nodeExe = ""
cands = Array( _
  "C:\Program Files\nodejs\node.exe", _
  "C:\Program Files (x86)\nodejs\node.exe", _
  sh.ExpandEnvironmentStrings("%LOCALAPPDATA%") & "\Programs\nodejs\node.exe", _
  sh.ExpandEnvironmentStrings("%APPDATA%") & "\npm\node.exe" _
)

For i = 0 To UBound(cands)
  If fso.FileExists(cands(i)) Then
    nodeExe = cands(i)
    Exit For
  End If
Next

If nodeExe = "" Then
  On Error Resume Next
  Set oExec = sh.Exec("cmd /c where node 2>nul")
  If Err.Number = 0 Then
    found = Trim(oExec.StdOut.ReadAll)
    If found <> "" Then nodeExe = Trim(Split(found, vbCrLf)(0))
  End If
  Err.Clear
  On Error GoTo 0
End If

If nodeExe = "" Then
  MsgBox "Node.js not found. Please install Node.js LTS.", 16, "ChordLab"
  WScript.Quit 1
End If

sh.CurrentDirectory = base
sh.Run """" & nodeExe & """ """ & base & "\local-server.js""", 0, False
