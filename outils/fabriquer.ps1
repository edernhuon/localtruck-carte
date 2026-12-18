# LocalTruck – fabrique NOTRE carte sur le PC, à partir des données IGN déjà téléchargées (telecharger.ps1).
# Étapes : préparation des données (preparer.py) -> tuiles (Planetiler) -> dossier « site » prêt à mettre en ligne (publier.ps1).
# Usage : powershell -File outils\fabriquer.ps1 [-Donnees <dossier>] [-SansPreparer]
param(
  [string]$Donnees = "$env:USERPROFILE\Desktop\LOCALTRUCK\carte-donnees",
  [string]$Outils = "$env:USERPROFILE\outils",
  [switch]$SansPreparer
)
$ErrorActionPreference = 'Stop'
$ici = $PSScriptRoot
$zone = '-5.25,46.8,-0.9,48.95'          # zone couverte par l'appli (ouest, sud, est, nord) : seules ces tuiles sont demandées
$gpkg = Join-Path $Donnees 'carte.gpkg'
$mbtiles = Join-Path $Donnees 'carte.mbtiles'
$site = Join-Path $Donnees 'site'

function Etape($t) { Write-Host ("{0:HH:mm:ss} {1}" -f (Get-Date), $t) }

if (-not $SansPreparer) {
  Etape 'Préparation des données IGN'
  & python -W ignore (Join-Path $ici 'preparer.py') $Donnees $gpkg
  if ($LASTEXITCODE) { throw 'préparation en échec' }
}

Etape 'Fabrication des tuiles (Planetiler)'
& (Join-Path $Outils 'jdk25\bin\java.exe') -Xmx24g -jar (Join-Path $Outils 'planetiler\planetiler.jar') generate-custom `
  --schema=(Join-Path $ici 'carte.yml') --prepa=$gpkg --bounds=$zone --output=$mbtiles --force `
  --tmpdir=(Join-Path $Donnees 'tmp')
if ($LASTEXITCODE) { throw 'Planetiler en échec' }

Etape 'Dossier du site'
if (Test-Path $site) { Remove-Item -Recurse -Force $site }
New-Item -ItemType Directory -Force (Join-Path $site 'polices') | Out-Null
& python -I (Join-Path $ici 'extraire.py') $mbtiles (Join-Path $site 'tuiles')
if ($LASTEXITCODE) { throw 'extraction en échec' }
foreach ($p in 'Noto Sans Regular', 'Noto Sans Medium', 'Noto Sans Italic') {
  Copy-Item -Recurse (Join-Path $Donnees "polices-src\fonts\$p") (Join-Path $site 'polices')
}
Copy-Item (Join-Path $ici '..\page\*') $site
New-Item -ItemType File (Join-Path $site '.nojekyll') | Out-Null
(Get-Date -Format 'yyyy-MM-dd') | Set-Content -Encoding ascii (Join-Path $site 'version.txt')
$f = Get-ChildItem -Recurse -File $site | Measure-Object Length -Sum
Etape ("Fini : {0} fichiers, {1:N0} Mo dans {2}" -f $f.Count, ($f.Sum / 1MB), $site)
