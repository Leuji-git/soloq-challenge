# =====================================================================
#  rappel-cle.ps1 — le rendez-vous quotidien de la clé Riot
#
#  Une clé de développement Riot meurt 24 h après sa création. Ce script
#  ne va PAS la chercher : il faudrait ton mot de passe et franchir leur
#  protection anti-robot, ce qui est contraire à leurs conditions et un
#  bon moyen de perdre ton compte. Ce clic-là reste à toi.
#
#  Il fait tout le reste :
#    1. il regarde si la clé en place répond encore ;
#    2. il t'ouvre le portail Riot ;
#    3. il attend que tu copies la nouvelle clé ;
#    4. il la pose dans Supabase et vérifie que le relevé repart.
#
#  Lancé tout seul chaque soir par la tâche planifiée que crée
#  planifier-cle.ps1. Tu peux aussi le lancer à la main :
#
#      .\rappel-cle.ps1
# =====================================================================

$ErrorActionPreference = "Stop"
$ici = $PSScriptRoot
try { $Host.UI.RawUI.WindowTitle = "SoloQ Challenge - cle API Riot" } catch { }

function Titre($texte) {
  Write-Host ""
  Write-Host "  $texte" -ForegroundColor Cyan
  Write-Host "  $('-' * $texte.Length)" -ForegroundColor DarkGray
  Write-Host ""
}

try {
  Titre "SoloQ Challenge - renouvellement de la cle Riot"

  # ---------------------------------------------------------------- etat
  # On interroge la fonction avant toute chose : si la cle tient encore,
  # autant le dire, ca evite de croire que le site est casse.
  $config = Get-Content (Join-Path $ici "config.js") -Raw
  $url = [regex]::Match($config, 'SUPABASE_URL\s*=\s*"([^"]+)"').Groups[1].Value
  $pub = [regex]::Match($config, 'SUPABASE_ANON_KEY\s*=\s*"([^"]+)"').Groups[1].Value

  Write-Host "  Je regarde si la cle en place repond encore..." -ForegroundColor DarkGray
  $vivante = $false
  try {
    $r = Invoke-RestMethod -Method Post -Uri "$url/functions/v1/riot" `
      -Headers @{ apikey = $pub; Authorization = "Bearer $pub"; "Content-Type" = "application/json" } `
      -Body '{"action":"sync"}' -TimeoutSec 60
    $refusee = @($r.errors) | Where-Object { $_ -match '40[13]|refus' }
    $vivante = -not $refusee
  } catch {
    Write-Host "  (la fonction n'a pas repondu : $($_.Exception.Message))" -ForegroundColor DarkGray
  }

  if ($vivante) {
    Write-Host "  La cle repond encore." -ForegroundColor Green
    Write-Host "  Elle mourra quand meme dans la nuit : autant la renouveler maintenant." -ForegroundColor DarkGray
  } else {
    Write-Host "  La cle ne repond plus. Le suivi est a l'arret." -ForegroundColor Yellow
  }

  # --------------------------------------------------------------- portail
  Write-Host ""
  Write-Host "  1." -ForegroundColor Cyan -NoNewline
  Write-Host " J'ouvre le portail Riot dans ton navigateur."
  Start-Process "https://developer.riotgames.com/"
  Write-Host "  2." -ForegroundColor Cyan -NoNewline
  Write-Host " Clique sur REGENERATE API KEY, puis copie la cle affichee (Ctrl+C)."
  Write-Host "  3." -ForegroundColor Cyan -NoNewline
  Write-Host " Reviens ici."
  Write-Host ""
  Write-Host "  Attention : regenerer une cle invalide la precedente sur-le-champ." -ForegroundColor DarkGray
  Write-Host "  Copie bien CELLE QUI EST AFFICHEE A CET INSTANT." -ForegroundColor DarkGray
  Write-Host ""
  Read-Host "  Appuie sur Entree quand la cle est copiee"

  # ----------------------------------------------------------------- pose
  # maj-cle.ps1 fait tout le travail : verification de forme, envoi du
  # secret, attente de propagation, releve de controle. On ne reecrit
  # rien ici, on l'appelle — une seule verite pour cette operation.
  $maj = Join-Path $ici "maj-cle.ps1"
  for ($essai = 1; $essai -le 3; $essai++) {
    Write-Host ""
    & $maj
    if ($LASTEXITCODE -eq 0) { break }
    if ($essai -lt 3) {
      Write-Host ""
      $rep = Read-Host "  Recopie la cle et reessaie ? (O/n)"
      if ($rep -match '^[nN]') { break }
    }
  }
}
catch {
  Write-Host ""
  Write-Host "  Quelque chose a casse : $($_.Exception.Message)" -ForegroundColor Red
  Write-Host "  $($_.ScriptStackTrace)" -ForegroundColor DarkGray
}
finally {
  Write-Host ""
  Read-Host "  Entree pour fermer"
}
