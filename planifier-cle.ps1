# =====================================================================
#  planifier-cle.ps1 — le rendez-vous de 20 h, tous les soirs
#
#  Crée une tâche planifiée Windows qui ouvre rappel-cle.ps1 chaque jour
#  à 20 h. Pas besoin d'être administrateur : la tâche t'appartient et
#  tourne dans ta session, pour que la fenêtre soit visible et que tu
#  puisses y coller la clé.
#
#  USAGE
#      .\planifier-cle.ps1                  installe à 20 h
#      .\planifier-cle.ps1 -Heure 19:30     installe à une autre heure
#      .\planifier-cle.ps1 -Supprimer       retire la tâche
#
#  POURQUOI 20 h ET PAS « AU DÉMARRAGE »
#  Une clé Riot meurt 24 h après sa création. Si tu la renouvelles tous
#  les jours à la même heure, l'expiration tombe toujours en dehors de
#  tes heures de jeu. Au démarrage, elle tomberait n'importe quand.
#
#  SI LE PC EST ÉTEINT À 20 h
#  La tâche est marquée « StartWhenAvailable » : elle se rattrape au
#  prochain allumage au lieu de sauter la journée.
# =====================================================================

param(
  [switch]$Supprimer,
  [string]$Heure = "20:00"
)

$ErrorActionPreference = "Stop"
$nom = "SoloQ Challenge - cle Riot"

# ---------------------------------------------------------- suppression
if ($Supprimer) {
  $existe = Get-ScheduledTask -TaskName $nom -ErrorAction SilentlyContinue
  if ($null -eq $existe) {
    Write-Host "Aucune tache '$nom' a retirer." -ForegroundColor Yellow
    exit 0
  }
  Unregister-ScheduledTask -TaskName $nom -Confirm:$false
  Write-Host "Tache '$nom' retiree." -ForegroundColor Green
  exit 0
}

# -------------------------------------------------------------- controles
$script = Join-Path $PSScriptRoot "rappel-cle.ps1"
if (-not (Test-Path $script)) {
  Write-Host "rappel-cle.ps1 est introuvable a cote de ce script." -ForegroundColor Red
  exit 1
}

$jeton = Join-Path $env:USERPROFILE ".soloq-supabase-token"
if (-not (Test-Path $jeton)) {
  Write-Host "Le jeton Supabase n'est pas encore pose." -ForegroundColor Yellow
  Write-Host "  La tache sera quand meme creee, mais elle echouera a l'envoi."
  Write-Host "  Pose-le une bonne fois :"
  Write-Host "    `"sbp_ton_jeton`" | Set-Content `"$jeton`""
  Write-Host ""
}

try { $quand = [datetime]::ParseExact($Heure, "HH:mm", $null) }
catch {
  Write-Host "Heure illisible : '$Heure'. Attendu HH:mm, par exemple 20:00." -ForegroundColor Red
  exit 1
}

# ------------------------------------------------------------ la tache
# -WindowStyle Normal : la fenetre DOIT etre visible, c'est elle qui
# attend que tu colles la cle. Une tache silencieuse ne servirait a rien.
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
  -Argument ("-NoProfile -ExecutionPolicy Bypass -WindowStyle Normal -File `"$script`"") `
  -WorkingDirectory $PSScriptRoot

$declencheur = New-ScheduledTaskTrigger -Daily -At $quand

# Interactive : la tache tourne dans ta session ouverte, sinon la
# fenetre s'ouvrirait sur un bureau que personne ne regarde.
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" `
  -LogonType Interactive -RunLevel Limited

$reglages = New-ScheduledTaskSettingsSet `
  -StartWhenAvailable `
  -ExecutionTimeLimit (New-TimeSpan -Hours 2) `
  -DontStopIfGoingOnBatteries `
  -AllowStartIfOnBatteries

Register-ScheduledTask -TaskName $nom `
  -Action $action -Trigger $declencheur -Principal $principal -Settings $reglages `
  -Description "Ouvre le renouvellement de la cle API Riot du SoloQ Challenge." `
  -Force | Out-Null

$t = Get-ScheduledTaskInfo -TaskName $nom
Write-Host ""
Write-Host "Tache creee." -ForegroundColor Green
Write-Host "  nom           : $nom"
Write-Host "  tous les jours: $($quand.ToString('HH:mm'))"
Write-Host "  prochaine fois: $($t.NextRunTime)"
Write-Host ""
Write-Host "Pour l'essayer tout de suite :" -ForegroundColor Cyan
Write-Host "  Start-ScheduledTask -TaskName `"$nom`""
Write-Host ""
Write-Host "Pour la retirer :" -ForegroundColor Cyan
Write-Host "  .\planifier-cle.ps1 -Supprimer"
