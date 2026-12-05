Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\LENOVO\Documents\Asistente_IA"
WshShell.Run """C:\Users\LENOVO\AppData\Local\Microsoft\WindowsApps\pythonw.exe"" main.py", 0, False
