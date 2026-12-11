# hochladen.ps1 (PROJ-19): lädt die Cooldown-Stände des Add-ons ins Bot-Repo, wenn sich eine
# MagicPaths.lua geändert hat. Läuft jede Minute als Windows-Aufgabe (siehe einrichten.ps1).
#   -Probe   nur einlesen und anzeigen, nichts hochladen
#   -Datei   statt des Spielordners eine einzelne Datei einlesen (für Tests)
param([switch]$Probe, [string]$Datei, [switch]$Immer)

$ErrorActionPreference = 'Stop'
$Ordner = $PSScriptRoot
$Einstellungen = Join-Path $Ordner 'einstellungen.json'
$Schluessel = Join-Path $Ordner 'schluessel.dat'
$Merker = Join-Path $Ordner 'letzter-stand.txt'
$Protokoll = Join-Path $Ordner 'hochladen.log'

function Write-Protokoll([string]$text) {
    $zeile = '{0:yyyy-MM-dd HH:mm:ss}  {1}' -f (Get-Date), $text
    if ($Probe) { Write-Host $zeile; return }
    try {
        if ((Test-Path $Protokoll) -and (Get-Item $Protokoll).Length -gt 200KB) {
            Move-Item $Protokoll "$Protokoll.alt" -Force
        }
        Add-Content -Path $Protokoll -Value $zeile -Encoding UTF8
    } catch { }
}

# Lua-Zeichenkette ohne Anführungszeichen -> Text (WoW schreibt \" \\ \n und \ddd)
function ConvertFrom-LuaText([string]$roh) {
    $sb = New-Object System.Text.StringBuilder
    $i = 0
    while ($i -lt $roh.Length) {
        $c = $roh[$i]
        if ($c -eq '\' -and $i + 1 -lt $roh.Length) {
            $n = $roh[$i + 1]
            if ($n -match '\d') {
                $m = [regex]::Match($roh.Substring($i + 1), '^\d{1,3}')
                [void]$sb.Append([char][int]$m.Value)
                $i += 1 + $m.Length
                continue
            }
            switch ($n) {
                'n' { [void]$sb.Append("`n") }
                't' { [void]$sb.Append("`t") }
                default { [void]$sb.Append($n) }
            }
            $i += 2
            continue
        }
        [void]$sb.Append($c)
        $i++
    }
    return $sb.ToString()
}

# Den Bereich ["crafts"] = { ... } aus einer MagicPaths.lua lesen
function Read-Crafts([string]$text) {
    $liste = @()
    $start = [regex]::Match($text, '\["crafts"\]\s*=\s*\{')
    if (-not $start.Success) { return $liste }
    $i = $start.Index + $start.Length
    $tiefe = 1
    $inText = $false
    $ende = $text.Length
    while ($i -lt $text.Length) {
        $c = $text[$i]
        if ($inText) {
            if ($c -eq '\') { $i += 2; continue }
            if ($c -eq '"') { $inText = $false }
        } elseif ($c -eq '"') { $inText = $true }
        elseif ($c -eq '{') { $tiefe++ }
        elseif ($c -eq '}') { $tiefe--; if ($tiefe -eq 0) { $ende = $i; break } }
        $i++
    }
    $bereich = $text.Substring($start.Index + $start.Length, $ende - $start.Index - $start.Length)
    $eintraege = [regex]::Matches($bereich, '\[\s*"(?:[^"\\]|\\.)*"\s*\]\s*=\s*\{((?:[^{}"]|"(?:[^"\\]|\\.)*")*)\}')
    foreach ($e in $eintraege) {
        $f = @{}
        foreach ($m in [regex]::Matches($e.Groups[1].Value, '\["(\w+)"\]\s*=\s*("(?:[^"\\]|\\.)*"|-?[\d.]+|true|false)')) {
            $wert = $m.Groups[2].Value
            if ($wert.StartsWith('"')) { $wert = ConvertFrom-LuaText $wert.Substring(1, $wert.Length - 2) }
            $f[$m.Groups[1].Value] = $wert
        }
        if (-not $f.name -or $f.craft -notin @('M', 'T') -or -not $f.bereitAb -or -not $f.stand) { continue }
        $liste += [ordered]@{
            name     = $f.name
            craft    = $f.craft
            bereitAb = [long][double]$f.bereitAb
            stand    = [long][double]$f.stand
            aus      = ($f.aus -eq 'true')
            zusatz   = if ($f.zusatz) { $f.zusatz } else { '' }
        }
    }
    return $liste
}

# Alle Accounts zusammen: je Charakter und Craft der neueste Stand
function Merge-Staende($dateien) {
    $alle = @{}
    foreach ($d in $dateien) {
        $text = [System.IO.File]::ReadAllText($d, [System.Text.Encoding]::UTF8)
        foreach ($e in (Read-Crafts $text)) {
            $k = $e.name.ToLowerInvariant() + '|' + $e.craft
            if (-not $alle.ContainsKey($k) -or $e.stand -gt $alle[$k].stand) { $alle[$k] = $e }
        }
    }
    return @($alle.Keys | Sort-Object | ForEach-Object { $alle[$_] })
}

function Get-Token {
    $sicher = (Get-Content $Schluessel -Raw).Trim() | ConvertTo-SecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sicher)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}

function Send-Datei($repo, $pfad, [string]$inhalt, $token) {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $kopf = @{
        Authorization          = "Bearer $token"
        Accept                 = 'application/vnd.github+json'
        'X-GitHub-Api-Version' = '2022-11-28'
        'User-Agent'           = 'magic-paths-hochladen'
    }
    $url = "https://api.github.com/repos/$repo/contents/$pfad"
    $sha = $null
    try { $sha = (Invoke-RestMethod -Uri $url -Headers $kopf -Method Get -UseBasicParsing).sha }
    catch { if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -ne 404) { throw } }
    $koerper = @{
        message = "Hochladen $(Split-Path $pfad -Leaf)"
        content = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($inhalt))
    }
    if ($sha) { $koerper.sha = $sha }
    $json = $koerper | ConvertTo-Json -Compress
    Invoke-RestMethod -Uri $url -Headers $kopf -Method Put -UseBasicParsing `
        -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($json)) | Out-Null
}

# ---------- Ablauf ----------
try {
    if ($Datei) {
        $dateien = @(Get-Item $Datei)
        $cfg = [pscustomobject]@{ repo = '(Probe)'; pc = $env:COMPUTERNAME }
    } else {
        $cfg = Get-Content $Einstellungen -Raw -Encoding UTF8 | ConvertFrom-Json
        $dateien = @(Get-ChildItem -Path (Join-Path $cfg.spielordner 'WTF\Account\*\SavedVariables\MagicPaths.lua') -ErrorAction SilentlyContinue)
    }
    if ($dateien.Count -eq 0) { Write-Protokoll 'Keine MagicPaths.lua gefunden.'; exit 0 }

    $fingerabdruck = ($dateien | Sort-Object FullName | ForEach-Object { "$($_.FullName)|$($_.LastWriteTimeUtc.Ticks)|$($_.Length)" }) -join "`n"
    if (-not $Probe -and -not $Immer -and (Test-Path $Merker) -and ((Get-Content $Merker -Raw) -eq $fingerabdruck)) { exit 0 }

    $staende = Merge-Staende ($dateien | ForEach-Object { $_.FullName })
    $daten = [ordered]@{
        pc          = $cfg.pc
        hochgeladen = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        staende     = $staende
    }
    $inhalt = ConvertTo-Json -InputObject $daten -Depth 5
    if ($staende.Count -eq 0) { $inhalt = $inhalt -replace '"staende":\s*(null|\{\s*\})', '"staende": []' }

    if ($Probe) { Write-Output $inhalt; exit 0 }

    Send-Datei $cfg.repo "daten/eingang/$($cfg.pc).json" $inhalt (Get-Token)
    Set-Content -Path $Merker -Value $fingerabdruck -NoNewline -Encoding UTF8
    Write-Protokoll "Hochgeladen: $($staende.Count) Stände aus $($dateien.Count) Datei(en)."
    exit 0
} catch {
    Write-Protokoll "Fehler: $($_.Exception.Message)"
    exit 1
}
