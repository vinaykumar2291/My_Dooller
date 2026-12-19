' AIOverLay Silent Launcher
' Double-click this to start AIOverLay without a console window
' Run this VBS file directly

Option Explicit

Dim objShell, objFSO, strScriptDir, strProjectDir, strCmd
Dim objExec, strOutput

Set objShell = CreateObject("WScript.Shell")
Set objFSO = CreateObject("Scripting.FileSystemObject")

' Get the directory where this script is located
strScriptDir = objFSO.GetParentFolderName(WScript.ScriptFullName)
strProjectDir = strScriptDir & "\AIOverLay"

' Check if AIOverLay folder exists
If Not objFSO.FolderExists(strProjectDir) Then
    ' Try current directory
    If objFSO.FileExists(strScriptDir & "\package.json") Then
        strProjectDir = strScriptDir
    Else
        MsgBox "AIOverLay not found!" & vbCrLf & _
               "Please place this file in the same folder as AIOverLay" & vbCrLf & _
               "Or create a shortcut pointing to the AIOverLay folder.", vbCritical, "AIOverLay Launcher"
        WScript.Quit 1
    End If
End If

' Change to project directory
objShell.CurrentDirectory = strProjectDir

' Check if dependencies are installed
If Not objFSO.FolderExists(strProjectDir & "\node_modules") Then
    ' Show installing message
    Dim msgBoxResult
    msgBoxResult = MsgBox("First run detected - dependencies need to be installed." & vbCrLf & _
                          "This will take 1-2 minutes. Continue?", vbYesNo + vbInformation, "AIOverLay Setup")
    
    If msgBoxResult = vbNo Then
        WScript.Quit 1
    End If
    
    ' Run npm install with a visible window
    objShell.Run "cmd /k npm install", 1, True
    
    ' Check if install succeeded
    If Not objFSO.FolderExists(strProjectDir & "\node_modules") Then
        MsgBox "Failed to install dependencies. Please run 'npm install' manually.", vbCritical, "AIOverLay Error"
        WScript.Quit 1
    End If
End If

' Start AIOverLay
' Use cmd /k to keep window open and show output
objShell.Run "cmd /k npm run dev", 1, False

' Small delay to let it start
WScript.Sleep 1000

MsgBox "AIOverLay is starting!" & vbCrLf & vbCrLf & _
       "The dashboard will open at: http://localhost:5173" & vbCrLf & _
       "Electron window will appear automatically." & vbCrLf & vbCrLf & _
       "After dashboard opens:" & vbCrLf & _
       "1. Click 'Start New Interview'" & vbCrLf & _
       "2. Fill in company, role, upload resume" & vbCrLf & _
       "3. Press 'Start Interview'" & vbCrLf & _
       "4. Click 'Open Floating Overlay' for live AI help", vbInformation, "AIOverLay Started"
