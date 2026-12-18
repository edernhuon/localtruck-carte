# Télécharge sur le PC les données IGN (BD TOPO des départements, Admin Express) et Natural Earth, dernière édition.
# Les fichiers se téléchargent en parallèle ; un téléchargement interrompu reprend où il s'était arrêté.
# Usage : powershell -File telecharger.ps1 -Dossier "$env:USERPROFILE\Desktop\LOCALTRUCK\carte-donnees"
param([string]$Dossier = "$PSScriptRoot\..\..\carte-donnees", [string[]]$Deps = @('022', '029', '035', '044', '056'))
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force $Dossier | Out-Null
$curl = "$env:SystemRoot\System32\curl.exe"

function Get-Derniere([string]$res, [string]$query, [string]$motif) {
  $xml = & $curl -sSf "https://data.geopf.fr/telechargement/resource/$($res)?$query&limit=200"
  $ids = [regex]::Matches(($xml -join "`n"), $motif) | ForEach-Object { $_.Value } | Sort-Object -Unique
  ($ids | Sort-Object { ($_ -split '_')[-1] } | Select-Object -Last 1)
}

$liste = @()
foreach ($d in $Deps) {
  $id = Get-Derniere 'BDTOPO' "zone=D$d&format=GPKG" "BDTOPO_[0-9-]+_TOUSTHEMES_GPKG_LAMB93_D$($d)_[0-9-]+"
  $liste += , @("https://data.geopf.fr/telechargement/download/BDTOPO/$id/$id.7z", "$id.7z")
}
$ae = Get-Derniere 'ADMIN-EXPRESS-COG' 'zone=FXX&format=GPKG' 'ADMIN-EXPRESS-COG_[0-9-]+__GPKG_LAMB93_FXX_[0-9-]+'
$liste += , @("https://data.geopf.fr/telechargement/download/ADMIN-EXPRESS-COG/$ae/$ae.7z", "$ae.7z")
$liste += , @('https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_0_countries.zip', 'ne_10m_admin_0_countries.zip')

$procs = @()
foreach ($f in $liste) {
  $dest = Join-Path $Dossier $f[1]
  if (Test-Path $dest) { Write-Output "déjà là : $($f[1])"; continue }
  $p = Start-Process -FilePath $curl -ArgumentList @('-sSfL', '--retry', '5', '--retry-delay', '10', '-C', '-', '-o', "`"$dest.part`"", $f[0]) -PassThru -NoNewWindow
  $null = $p.Handle      # sans cela, Windows PowerShell ne sait pas lire le code de retour
  $procs += , @($p, $dest)
}
$ok = $true
foreach ($p in $procs) {
  $p[0].WaitForExit()
  if ($p[0].ExitCode -eq 0) { Move-Item -Force "$($p[1]).part" $p[1]; Write-Output ("reçu : {0} ({1:N0} Mo)" -f (Split-Path $p[1] -Leaf), ((Get-Item $p[1]).Length / 1MB)) }
  else { $ok = $false; Write-Output "échec ($($p[0].ExitCode)) : $(Split-Path $p[1] -Leaf)" }
}
if ($ok) { Write-Output 'fini' } else { exit 1 }
