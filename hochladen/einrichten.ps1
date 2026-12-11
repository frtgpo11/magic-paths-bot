# einrichten.ps1 (PROJ-19): einmal pro PC. Fragt Spielordner und Zugangsschlüssel ab,
# legt die Windows-Aufgabe „Magic Paths hochladen“ an und lädt einmal zur Probe hoch.
$ErrorActionPreference = 'Stop'
$Ordner = $PSScriptRoot
$Repo = 'frtgpo11/magic-paths-bot'
$Aufgabe = 'Magic Paths hochladen'

function Test-Spielordner([string]$pfad) {
    return $pfad -and (Test-Path (Join-Path $pfad 'WTF\Account'))
}

Write-Host ''
Write-Host 'Magic Paths: Hochlade-Programm einrichten' -ForegroundColor Yellow
Write-Host '------------------------------------------'

# 1. Spielordner
$vorschlag = $null
foreach ($laufwerk in (Get-PSDrive -PSProvider FileSystem | ForEach-Object { $_.Root })) {
    foreach ($teil in @('World of Warcraft\_forever_', 'Spiele\World of Warcraft\_forever_', 'Games\World of Warcraft\_forever_',
                        'Program Files (x86)\World of Warcraft\_forever_', 'Program Files\World of Warcraft\_forever_')) {
        $p = Join-Path $laufwerk $teil
        if (Test-Spielordner $p) { $vorschlag = $p; break }
    }
    if ($vorschlag) { break }
}
while ($true) {
    if ($vorschlag) {
        $eingabe = Read-Host "Spielordner [$vorschlag] (Enter = übernehmen)"
        if (-not $eingabe) { $eingabe = $vorschlag }
    } else {
        $eingabe = Read-Host 'Spielordner (der Ordner _forever_, in dem WTF liegt)'
    }
    $eingabe = $eingabe.Trim('"', ' ')
    if (Test-Spielordner $eingabe) { $spielordner = $eingabe; break }
    Write-Host 'Dort gibt es keinen Ordner WTF\Account. Bitte noch einmal.' -ForegroundColor Red
    $vorschlag = $null
}

# 2. Zugangsschlüssel (wird verschlüsselt gespeichert, nur dieses Windows-Konto kann ihn lesen)
$sicher = Read-Host 'Zugangsschlüssel von Olaf einfügen (Rechtsklick fügt ein, Anzeige bleibt leer)' -AsSecureString
if ($sicher.Length -lt 20) { Write-Host 'Der Schlüssel ist zu kurz. Abbruch.' -ForegroundColor Red; exit 1 }
$sicher | ConvertFrom-SecureString | Set-Content -Path (Join-Path $Ordner 'schluessel.dat') -Encoding ASCII

$pc = ($env:COMPUTERNAME -replace '[^A-Za-z0-9_-]', '_')
[ordered]@{ repo = $Repo; spielordner = $spielordner; pc = $pc } | ConvertTo-Json |
    Set-Content -Path (Join-Path $Ordner 'einstellungen.json') -Encoding UTF8
Remove-Item (Join-Path $Ordner 'letzter-stand.txt') -ErrorAction SilentlyContinue

# 3. Windows-Aufgabe: jede Minute, bei der Anmeldung und beim Herunterfahren/Neustarten (Ereignis 1074)
$skript = Join-Path $Ordner 'hochladen.ps1'
$befehl = "--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$skript`""
$benutzer = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$beginn = (Get-Date).AddMinutes(1).ToString('yyyy-MM-ddTHH:mm:00')
function ConvertTo-Xml([string]$t) { return [Security.SecurityElement]::Escape($t) }
$xml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Lädt die Cooldown-Stände von Magic Paths hoch (PROJ-19).</Description></RegistrationInfo>
  <Triggers>
    <TimeTrigger>
      <StartBoundary>$beginn</StartBoundary>
      <Repetition><Interval>PT1M</Interval><StopAtDurationEnd>false</StopAtDurationEnd></Repetition>
      <Enabled>true</Enabled>
    </TimeTrigger>
    <LogonTrigger><Enabled>true</Enabled><UserId>$(ConvertTo-Xml $benutzer)</UserId></LogonTrigger>
    <EventTrigger>
      <Enabled>true</Enabled>
      <Subscription>&lt;QueryList&gt;&lt;Query Id="0" Path="System"&gt;&lt;Select Path="System"&gt;*[System[Provider[@Name='User32'] and EventID=1074]]&lt;/Select&gt;&lt;/Query&gt;&lt;/QueryList&gt;</Subscription>
    </EventTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author"><UserId>$(ConvertTo-Xml $benutzer)</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>
    <ExecutionTimeLimit>PT2M</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec><Command>conhost.exe</Command><Arguments>$(ConvertTo-Xml $befehl)</Arguments></Exec>
  </Actions>
</Task>
"@
$datei = Join-Path $env:TEMP 'magic-paths-aufgabe.xml'
[IO.File]::WriteAllText($datei, $xml, [Text.Encoding]::Unicode)
schtasks.exe /Create /TN $Aufgabe /XML $datei /F | Out-Null
$ok = $LASTEXITCODE -eq 0
Remove-Item $datei -ErrorAction SilentlyContinue
if (-not $ok) { Write-Host 'Die Windows-Aufgabe ließ sich nicht anlegen.' -ForegroundColor Red; exit 1 }

# 4. Probe: einmal hochladen
Write-Host 'Lade zur Probe hoch ...'
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $skript -Immer
if ($LASTEXITCODE -eq 0) {
    Write-Host ''
    Write-Host 'Fertig. Ab jetzt lädt dieser PC nach jedem Ausloggen oder Neu laden selbst hoch.' -ForegroundColor Green
} else {
    Write-Host ''
    Write-Host 'Die Aufgabe ist angelegt, aber die Probe ging schief. Letzte Zeile aus hochladen.log:' -ForegroundColor Red
    Get-Content (Join-Path $Ordner 'hochladen.log') -Tail 1
    Write-Host 'Meist ist der Schlüssel falsch oder abgelaufen. Einrichten.cmd einfach noch einmal starten.'
}
