# Installation de WanGP (génération vidéo locale) sur un PC Windows avec carte graphique NVIDIA.
# Ce script vit dans un dossier WanGP, à côté de « Installer WanGP.bat » : il y écrit son journal (installation.log,
# etat.txt, installation.json), qu'un agent peut suivre à distance. Les clips générés vont dans « Clips IA », à côté.
# WanGP lui-même s'installe dans C:\Outils-IA (ou D:\Outils-IA si C: manque de place).
# Relançable sans risque : chaque étape déjà faite est sautée ou refaite proprement.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$Here   = Split-Path -Parent $MyInvocation.MyCommand.Path
$Hub    = Split-Path -Parent $Here
$Log    = Join-Path $Here 'installation.log'
$Status = Join-Path $Here 'etat.txt'
$OutDir = Join-Path $Hub 'Clips IA'
$Port   = 7870

$MinGitUrl = 'https://github.com/git-for-windows/git/releases/download/v2.54.0.windows.1/MinGit-2.54.0-64-bit.zip'
$UvUrl     = 'https://github.com/astral-sh/uv/releases/download/0.13.10/uv-x86_64-pc-windows-msvc.zip'
$RepoUrl   = 'https://github.com/deepbeepmeep/Wan2GP.git'
$PyVer     = '3.11.14'
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)

function Write-Log([string]$m) {
    $line = '[{0}] {1}' -f (Get-Date -Format 'HH:mm:ss'), $m
    Write-Host $line -ForegroundColor Cyan
    Add-Content -Path $Log -Value $line -Encoding UTF8
}
function Set-State([string]$s) { Set-Content -Path $Status -Value $s -Encoding UTF8 }
function Write-Bat([string]$path, [string]$text) {
    $t = "@echo off`r`nchcp 65001 >nul`r`n" + ($text -replace "`r?`n", "`r`n")
    [IO.File]::WriteAllText($path, $t, $Utf8NoBom)
}
function Invoke-Step([string]$what, [string]$cmdline) {
    Write-Log ">>> $what"
    Add-Content -Path $Log -Value ('    ' + $cmdline) -Encoding UTF8
    $tmp = Join-Path $env:TEMP ('wangp_etape_{0}.cmd' -f ([guid]::NewGuid().ToString('N')))
    Write-Bat $tmp ($cmdline + "`r`nexit /b %errorlevel%`r`n")
    cmd /d /c "`"$tmp`" 2>&1" | ForEach-Object {
        Write-Host $_
        Add-Content -Path $Log -Value $_ -Encoding UTF8
    }
    $code = $LASTEXITCODE
    Remove-Item $tmp -Force -ErrorAction SilentlyContinue
    if ($code -ne 0) { throw ('Échec (code {0}) : {1}' -f $code, $what) }
}
function Get-File([string]$url, [string]$dest) {
    Write-Log "Téléchargement : $url"
    $curl = Join-Path $env:WINDIR 'System32\curl.exe'
    if (Test-Path $curl) {
        & $curl -L --fail --retry 3 --silent --show-error -o $dest $url
        if ($LASTEXITCODE -ne 0) { throw "Téléchargement impossible : $url" }
    } else {
        Invoke-WebRequest -Uri $url -OutFile $dest -UseBasicParsing
    }
}

try {
    Set-Content -Path $Log -Value ('Installation de WanGP, démarrée le {0}' -f (Get-Date -Format 'dd/MM/yyyy HH:mm:ss')) -Encoding UTF8
    Set-State 'EN COURS : vérifications'
    $env:PYTHONUNBUFFERED = '1'
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'

    # 0. Vérifications : Windows, mémoire, carte graphique, pilote, disques
    $os = Get-CimInstance Win32_OperatingSystem
    Write-Log ('Windows : {0} (build {1})' -f $os.Caption, $os.BuildNumber)
    $ram = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
    Write-Log ('Mémoire vive : {0} Go' -f $ram)

    $smi = Join-Path $env:WINDIR 'System32\nvidia-smi.exe'
    if (-not (Test-Path $smi)) {
        $c = Get-Command nvidia-smi -ErrorAction SilentlyContinue
        if ($c) { $smi = $c.Source } else { Set-State 'ERREUR : pilote NVIDIA introuvable'; throw 'Pilote NVIDIA introuvable (nvidia-smi absent).' }
    }
    $gpu = (& $smi '--query-gpu=name,driver_version,memory.total,memory.used' '--format=csv,noheader' | Select-Object -First 1)
    Write-Log ('Carte graphique : {0}' -f $gpu)
    $drv = ($gpu -split ',')[1].Trim()
    $drvMajor = [int]($drv.Split('.')[0])
    if ($drvMajor -lt 580) {
        Set-State ('ERREUR : pilote NVIDIA {0} trop ancien (580 minimum)' -f $drv)
        throw ('Le pilote NVIDIA ({0}) est trop ancien : il faut la version 580 ou plus. Mettez-le à jour avec l''application NVIDIA (onglet Pilotes), puis relancez Installer WanGP.' -f $drv)
    }

    $disks = @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3')
    foreach ($d in $disks) { Write-Log ('Disque {0} : {1} Go libres sur {2} Go' -f $d.DeviceID, [math]::Round($d.FreeSpace / 1GB), [math]::Round($d.Size / 1GB)) }
    try { Get-PhysicalDisk | ForEach-Object { Write-Log ('Disque physique : {0} ({1}, {2} Go)' -f $_.FriendlyName, $_.MediaType, [math]::Round($_.Size / 1GB)) } } catch {}

    $cDisk = $disks | Where-Object { $_.DeviceID -eq 'C:' }
    $dDisk = $disks | Where-Object { $_.DeviceID -eq 'D:' }
    $existing = @('C:\Outils-IA\WanGP', 'D:\Outils-IA\WanGP') | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($existing) { $Root = Split-Path $existing -Parent }
    elseif ($cDisk -and $cDisk.FreeSpace -ge 60GB) { $Root = 'C:\Outils-IA' }
    elseif ($dDisk -and $dDisk.FreeSpace -ge 60GB) { $Root = 'D:\Outils-IA' }
    else {
        $best = $disks | Sort-Object FreeSpace -Descending | Select-Object -First 1
        if ($best.FreeSpace -lt 40GB) {
            Set-State 'ERREUR : pas assez de place sur les disques (40 Go minimum)'
            throw ('Pas assez de place : il faut au moins 40 Go libres (le plus grand espace libre est de {0} Go sur {1}).' -f [math]::Round($best.FreeSpace / 1GB), $best.DeviceID)
        }
        $Root = $best.DeviceID + '\Outils-IA'
    }
    Write-Log ('Dossier d''installation : {0}' -f $Root)
    $Tools = Join-Path $Root 'outils'
    $W = Join-Path $Root 'WanGP'
    New-Item -ItemType Directory -Force -Path $Tools | Out-Null
    New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

    # 1. Git (portable, sans droits administrateur)
    Set-State 'EN COURS : outils (Git, uv, Python)'
    $GitCmdDir = ''
    $gitCmd = Get-Command git -ErrorAction SilentlyContinue
    if ($gitCmd) {
        Write-Log ('Git déjà présent : {0}' -f $gitCmd.Source)
    } else {
        $GitDir = Join-Path $Tools 'git'
        if (-not (Test-Path (Join-Path $GitDir 'cmd\git.exe'))) {
            $zip = Join-Path $Tools 'mingit.zip'
            Get-File $MinGitUrl $zip
            Expand-Archive -Path $zip -DestinationPath $GitDir -Force
            Remove-Item $zip -Force
        }
        $GitCmdDir = Join-Path $GitDir 'cmd'
        $env:Path = $GitCmdDir + ';' + $env:Path
        Write-Log 'Git portable prêt.'
    }

    # 2. uv (gestionnaire Python) et Python 3.11, rangés dans le dossier outils
    $UvDir = Join-Path $Tools 'uv'
    $Uv = Join-Path $UvDir 'uv.exe'
    if (-not (Test-Path $Uv)) {
        $zip = Join-Path $Tools 'uv.zip'
        Get-File $UvUrl $zip
        Expand-Archive -Path $zip -DestinationPath $UvDir -Force
        Remove-Item $zip -Force
        if (-not (Test-Path $Uv)) {
            $found = Get-ChildItem -Path $UvDir -Recurse -Filter 'uv.exe' | Select-Object -First 1
            if (-not $found) { throw 'uv.exe introuvable après extraction.' }
            $Uv = $found.FullName
            $UvDir = Split-Path $Uv -Parent
        }
    }
    $env:Path = $UvDir + ';' + $env:Path
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $Tools 'python'
    $env:UV_CACHE_DIR = Join-Path $Tools 'uv-cache'
    Invoke-Step 'Python 3.11 (via uv)' ('"{0}" python install {1}' -f $Uv, $PyVer)
    $Py = (& $Uv python find $PyVer | Select-Object -First 1)
    if (-not $Py) { throw 'Python 3.11 introuvable après installation.' }
    $Py = $Py.Trim()
    Write-Log ('Python : {0}' -f $Py)

    # 3. Code de WanGP
    Set-State 'EN COURS : téléchargement de WanGP'
    if (Test-Path (Join-Path $W '.git')) {
        Invoke-Step 'Mise à jour du code de WanGP' ('git -C "{0}" pull --ff-only' -f $W)
    } else {
        if (Test-Path $W) { Rename-Item -Path $W -NewName ('WanGP-ancien-' + (Get-Date -Format 'yyyyMMddHHmmss')) }
        Invoke-Step 'Téléchargement du code de WanGP' ('git clone --depth 1 {0} "{1}"' -f $RepoUrl, $W)
    }

    # 4. Installation automatique officielle (PyTorch avec CUDA, Triton, SageAttention, noyaux)
    Set-State 'EN COURS : installation de PyTorch et des dépendances (10 à 20 min)'
    Invoke-Step 'Installation automatique de WanGP (la plus longue étape)' ('cd /d "{0}" && "{1}" setup.py install --env uv --auto' -f $W, $Py)

    # 5. Vérification de la carte graphique depuis l'environnement de WanGP
    Set-State 'EN COURS : vérification de la carte graphique'
    $EnvPy = Join-Path $W 'env_uv\Scripts\python.exe'
    $check = Join-Path $Tools 'verif_gpu.py'
    $checkCode = @'
import torch
print("torch", torch.__version__, "cuda", torch.version.cuda)
ok = torch.cuda.is_available()
print("GPU OK" if ok else "GPU NON DETECTE", torch.cuda.get_device_name(0) if ok else "")
if ok:
    free, total = torch.cuda.mem_get_info()
    print("VRAM libre / totale (Go) :", round(free / 2**30, 1), "/", round(total / 2**30, 1))
    x = torch.randn(1024, 1024, device="cuda")
    print("calcul GPU :", float((x @ x).abs().mean()) > 0)
for mod in ("triton", "sageattention", "flash_attn"):
    try:
        m = __import__(mod)
        print(mod, "OK", getattr(m, "__version__", ""))
    except Exception as e:
        print(mod, "absent :", e)
raise SystemExit(0 if ok else 3)
'@
    [IO.File]::WriteAllText($check, $checkCode, $Utf8NoBom)
    Invoke-Step 'Vérification PyTorch et carte graphique' ('"{0}" "{1}"' -f $EnvPy, $check)

    # 6. Dossier de sortie des vidéos : "Clips IA", à côté du dossier WanGP
    $cfgTool = Join-Path $Tools 'regler_sorties.py'
    $cfgCode = @'
import json, sys
path, out = sys.argv[1], sys.argv[2]
try:
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
except FileNotFoundError:
    cfg = {}
for key in ("save_path", "image_save_path", "audio_save_path"):
    cfg[key] = out
with open(path, "w", encoding="utf-8") as f:
    json.dump(cfg, f, indent=4)
print("Sorties :", out)
print("Reglages :", json.dumps({k: v for k, v in cfg.items() if "path" not in k}))
'@
    [IO.File]::WriteAllText($cfgTool, $cfgCode, $Utf8NoBom)
    Invoke-Step 'Réglage du dossier de sortie' ('"{0}" "{1}" "{2}" "{3}"' -f $EnvPy, $cfgTool, (Join-Path $W 'wgp_config.json'), $OutDir)

    # 7. Lanceurs (WanGP, mise à jour) et raccourci « Lancer WanGP.bat » à côté du dossier WanGP
    $pathLine = $UvDir
    if ($GitCmdDir) { $pathLine = $GitCmdDir + ';' + $UvDir }
    $launcher = @"
title WanGP - laisser cette fenetre ouverte pendant les generations
cd /d "$W"
set "PATH=$pathLine;%PATH%"
set "UV_CACHE_DIR=$($env:UV_CACHE_DIR)"
set "UV_PYTHON_INSTALL_DIR=$($env:UV_PYTHON_INSTALL_DIR)"
set "PYTHONUTF8=1"
call "$W\env_uv\Scripts\activate.bat"
:boucle
python wgp.py --server-port $Port --open-browser %*
if %errorlevel% equ 42 goto boucle
pause
"@
    Write-Bat (Join-Path $W 'lancer-wangp.bat') $launcher

    $updater = @"
title Mise a jour de WanGP
cd /d "$W"
set "PATH=$pathLine;%PATH%"
set "UV_CACHE_DIR=$($env:UV_CACHE_DIR)"
set "UV_PYTHON_INSTALL_DIR=$($env:UV_PYTHON_INSTALL_DIR)"
set "PYTHONUTF8=1"
"$EnvPy" setup.py update
pause
"@
    Write-Bat (Join-Path $W 'mettre-a-jour-wangp.bat') $updater
    Write-Bat (Join-Path $Hub 'Lancer WanGP.bat') ("call `"$W\lancer-wangp.bat`" %*`r`n")

    $ver = (& cmd /d /c ('git -C "{0}" log -1 --format=%h_%cs' -f $W) | Select-Object -First 1)
    $info = [ordered]@{ racine = $Root; wangp = $W; python_env = $EnvPy; sorties = $OutDir; adresse = ('http://localhost:{0}' -f $Port); version = $ver; git = $GitCmdDir; uv = $Uv; installe_le = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') }
    [IO.File]::WriteAllText((Join-Path $Here 'installation.json'), ($info | ConvertTo-Json), $Utf8NoBom)

    $free = (Get-CimInstance Win32_LogicalDisk -Filter ("DeviceID='{0}'" -f $Root.Substring(0, 2))).FreeSpace
    Write-Log ('Place restante sur {0} : {1} Go' -f $Root.Substring(0, 2), [math]::Round($free / 1GB))

    Set-State ('OK : WanGP installé dans {0}' -f $W)
    Write-Log 'Installation terminée. Lancement de WanGP dans une nouvelle fenêtre...'
    Start-Process -FilePath (Join-Path $W 'lancer-wangp.bat') -WorkingDirectory $W
    exit 0
} catch {
    $msg = $_.Exception.Message
    Write-Host ''
    Write-Host ('PROBLÈME : {0}' -f $msg) -ForegroundColor Red
    Add-Content -Path $Log -Value ('ERREUR : {0}' -f $msg) -Encoding UTF8
    $cur = Get-Content -Path $Status -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not ($cur -like '*ERREUR*')) { Set-State ('ERREUR : {0}' -f $msg) }
    exit 1
}
