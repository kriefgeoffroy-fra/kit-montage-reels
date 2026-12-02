# Découpe des rushs trop lourds pour le transfert vers Claude (plus de 400 Mo par fichier).
# Lancé par « Decouper les gros rushs.bat », posé à côté de lui dans le dossier des rushs : on double-clique sur le .bat.
# Les rushs peuvent être dans ce dossier ou dans ses sous-dossiers (un par tournage, par exemple) ; le dossier morceaux et les
# dossiers Exports (vidéos finies) sont laissés de côté.
# Chaque rush de plus de 400 Mo est copié, sans réencodage, en morceaux de 410 000 000 octets dans le sous-dossier morceaux
# (20260101_120000.part00.mp4, 20260101_120000.part01.mp4...). Les rushs d'origine ne sont pas modifiés.
# Les rushs restent dans le dossier jusqu'à la version finale : un rush déjà découpé (tous ses morceaux là, de la bonne
# taille au total et plus récents que lui) est sauté, et le .bat se relance à chaque nouvel envoi sans tout recopier.
# Quand tout est fini, le fichier morceaux\FINI.txt apparaît (il est effacé au début de chaque passage).
$taille = 410000000
$dest = (New-Item -ItemType Directory -Force -Path morceaux).FullName
Remove-Item -LiteralPath (Join-Path $dest 'FINI.txt') -ErrorAction SilentlyContinue
Get-ChildItem -File -Recurse | Where-Object {
  $_.Extension -match '^\.(mp4|mov)$' -and $_.Length -gt 400MB -and
  -not $_.FullName.StartsWith($dest + '\', [System.StringComparison]::OrdinalIgnoreCase) -and
  $_.DirectoryName -notmatch '\\Exports(\\|$)'
} | ForEach-Object {
  $rush = $_
  $nb = [int][Math]::Ceiling($rush.Length / $taille)
  $total = [long]0
  $deja = $true
  for ($k = 0; $k -lt $nb; $k++) {
    $p = Join-Path $dest ('{0}.part{1:D2}{2}' -f $rush.BaseName, $k, $rush.Extension)
    if (-not (Test-Path -LiteralPath $p)) { $deja = $false; break }
    $m = Get-Item -LiteralPath $p
    if ($m.LastWriteTime -lt $rush.LastWriteTime) { $deja = $false; break }
    $total += $m.Length
  }
  if ($deja -and $total -eq $rush.Length) {
    Write-Host ('{0} : deja decoupe' -f $rush.Name)
    return
  }
  $src = [System.IO.File]::OpenRead($rush.FullName)
  $buf = New-Object byte[] (8MB)
  $i = 0
  try {
    while ($src.Position -lt $src.Length) {
      $dst = [System.IO.File]::Create((Join-Path $dest ('{0}.part{1:D2}{2}' -f $rush.BaseName, $i, $rush.Extension)))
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
  Write-Host ('{0} : {1} morceaux' -f $rush.Name, $i)
}
Set-Content -Path (Join-Path $dest 'FINI.txt') -Value (Get-Date)
