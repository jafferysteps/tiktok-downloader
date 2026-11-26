Set WshShell = CreateObject("WScript.Shell")
WshShell.Run chr(34) & WshShell.CurrentDirectory & "\Run_TikTok_Downloader.bat" & Chr(34), 0
Set WshShell = Nothing
