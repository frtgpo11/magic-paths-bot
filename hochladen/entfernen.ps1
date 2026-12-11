# entfernen.ps1 (PROJ-19): nimmt die Windows-Aufgabe und den gespeicherten Schlüssel wieder heraus.
$Ordner = $PSScriptRoot
schtasks.exe /Delete /TN 'Magic Paths hochladen' /F 2>$null | Out-Null
foreach ($d in 'schluessel.dat', 'einstellungen.json', 'letzter-stand.txt') {
    Remove-Item (Join-Path $Ordner $d) -ErrorAction SilentlyContinue
}
Write-Host 'Entfernt. Dieser PC lädt nichts mehr hoch. Den Ordner kannst du jetzt löschen.' -ForegroundColor Green
