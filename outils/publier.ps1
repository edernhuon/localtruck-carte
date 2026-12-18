# LocalTruck – met en ligne la carte fabriquée par fabriquer.ps1 (dossier « site ») sur GitHub Pages,
# en remplaçant entièrement la branche gh-pages du dépôt localtruck-carte (aucun historique gardé : seulement les tuiles finies).
# À lancer seulement après validation de la nouvelle carte. Les données brutes de l'IGN restent sur le PC.
# Réglage unique de GitHub Pages (source = branche gh-pages, dossier /) : voir le cahier des charges, 3.33.
param(
  [string]$Site = "$env:USERPROFILE\Desktop\LOCALTRUCK\carte-donnees\site",
  [string]$Depot = 'https://github.com/edernhuon/localtruck-carte.git'
)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path (Join-Path $Site 'tuiles'))) { throw "pas de carte dans $Site : lancer d'abord fabriquer.ps1" }
$version = (Get-Content (Join-Path $Site 'version.txt')).Trim()
Push-Location $Site
try {
  if (Test-Path .git) { Remove-Item -Recurse -Force .git }
  git init -q -b gh-pages
  git add -A
  git -c user.name=edernhuon -c user.email=edernhuon@users.noreply.github.com commit -q -m "Carte LocalTruck du $version (données IGN)"
  git push -q --force $Depot gh-pages
  if ($LASTEXITCODE) { throw 'envoi en échec' }
  Write-Host "Carte du $version envoyée sur la branche gh-pages."
} finally {
  if (Test-Path .git) { Remove-Item -Recurse -Force .git }
  Pop-Location
}
