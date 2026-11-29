# Découpe des rushs trop lourds pour le transfert vers Claude (plus de 400 Mo par fichier).
# Lancé par « Decouper les gros rushs.bat », posé à côté de lui dans le dossier des rushs : on double-clique sur le .bat.
# Chaque rush de plus de 400 Mo est copié, sans réencodage, en morceaux de 410 000 000 octets dans le sous-dossier morceaux
# (20260101_120000.part00.mp4, 20260101_120000.part01.mp4...). Les rushs d'origine ne sont pas modifiés.
# Quand tout est fini, le fichier morceaux\FINI.txt apparaît.
$taille = 410000000
$dest = (New-Item -ItemType Directory -Force -Path morceaux).FullName
Get-ChildItem -File | Where-Object { $_.Extension -match '^\.(mp4|mov)$' -and $_.Length -gt 400MB } | ForEach-Object {
  $src = [System.IO.File]::OpenRead($_.FullName)
  $buf = New-Object byte[] (8MB)
  $i = 0
  try {
    while ($src.Position -lt $src.Length) {
      $dst = [System.IO.File]::Create((Join-Path $dest ('{0}.part{1:D2}{2}' -f $_.BaseName, $i, $_.Extension)))
      try {
        $reste = [long][Math]::Min([long]$taille, $src.Length - $src.Position)
        while ($reste -gt 0) {
          $n = $src.Read($buf, 0, [int][Math]::Min([long]$buf.Length, $reste))
          if ($n -le 0) { break }
          $dst.Write($buf, 0, $n)
          $reste -= $n
        }
      } finally { $dst.Close() }
      $i++
    }
  } finally { $src.Close() }
  Write-Host ('{0} : {1} morceaux' -f $_.Name, $i)
}
Set-Content -Path (Join-Path $dest 'FINI.txt') -Value (Get-Date)
