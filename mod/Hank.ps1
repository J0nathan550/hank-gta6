# Installs, checks or removes Hank Coat in ONE VODKA folder. It asks for everything it isn't given.
#   Hank.ps1 install [-Vodka <folder>] [-Game <folder>] [-Vicerpf <folder>] [-ReplaceLoader yes|no] [-Always yes|no]
#   Hank.ps1 check   [-Vodka <folder>]
#   Hank.ps1 remove  [-Vodka <folder>]
# A folder may also be the program itself, or a folder a few levels above it.
param([ValidateSet('install', 'check', 'remove')][string]$What = 'install', [string]$Vodka, [string]$Game, [string]$Vicerpf,
  [ValidateSet('', 'yes', 'no')][string]$ReplaceLoader = '', [ValidateSet('', 'yes', 'no')][string]$Always = '')
$ErrorActionPreference = 'Stop'
function Stop-Here($text) { Write-Host "STOPPED: $text" -ForegroundColor Red; exit 1 }
function Get-Sum($path) { (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLower() }
trap { Write-Host "STOPPED: $_" -ForegroundColor Red; exit 1 }

function Find-Program([string]$place, [string]$exe) {
  $place = $place.Trim().Trim('"').TrimEnd('\')
  if (-not $place) { return $null }
  if ($place -match '^[A-Za-z]:$') { $place += '\' }
  if (Test-Path -LiteralPath $place -PathType Leaf) { if ((Split-Path -Leaf $place) -eq $exe) { return $place }; $place = Split-Path -Parent $place }
  if (-not (Test-Path -LiteralPath $place -PathType Container)) { return $null }
  $level = @($place)
  foreach ($depth in 0..3) {
    foreach ($d in $level) { if (Test-Path -LiteralPath (Join-Path $d $exe) -PathType Leaf) { return (Join-Path $d $exe) } }
    $level = @($level | ForEach-Object { Get-ChildItem -LiteralPath $_ -Directory -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName } })
  }
  return $null
}
function Get-Program([string]$given, [string]$exe, [string]$question, [string[]]$guesses = @()) {
  if ($given) { $f = Find-Program $given $exe; if ($f) { return $f }; Stop-Here "no $exe in '$given'" }
  foreach ($g in $guesses) { $f = Find-Program $g $exe; if ($f) { Write-Host "Found $f"; return $f } }
  while ($true) {
    $f = Find-Program (Read-Host $question) $exe
    if ($f) { Write-Host "Found $f"; return $f }
    Write-Host "There is no $exe in that folder. Try again (Ctrl+C stops)." -ForegroundColor Yellow
  }
}
function Get-Answer([string]$given, [string]$question) {
  if ($given) { return $given -eq 'yes' }
  while ($true) { switch -Regex ((Read-Host "$question (Y/N)").Trim()) { '^(y|yes)$' { return $true } '^(n|no)$' { return $false } } }
}

$map = 'characters_secondary_motion_asset_map.zsmam'
$character = 'Hank Coat.character'
$cloths3 = 'csw_hank_coat.zsm', 'csw_hank_tail_left.zsm', 'csw_hank_tail_right.zsm'
$gameMapSum = '9db13782921cae6fa0557de0cb248f0f5d765df6100be8169d816b2ea8b6bea4'   # the map in game 1.0.2.1
$ourMapSum = '5615205212034be6d32783f486237ac7c6ac5afcd0869748a14f33956227b2ba'    # the same with Hank added
$sums = @{
  'Hank Coat.character'     = 'd30ed41dd642ef0b4cab780e59ec622a5ea267613fae6da8d077bd2d93d4f5ae'
  'csw_hank_coat.zsm'       = '8768908f5b0cc38e58c228022984ebe4f62ebe36d710947de01ed4619d06e229'
  'csw_hank_tail_left.zsm'  = '636ef67ee201137e5a2797cb4bdc23245add403671a2e16a559fbc22ca9dbf7c'
  'csw_hank_tail_right.zsm' = '8a18e3ea825dc589082747440bbe18481476dbcf6c8a0fbbac7602740dc8f16f'
}
$earlier = @('01a46f25aacc165905880953429b28fa04e448b05a9a203aa910cb0cc8ac5986', '3dee55ae30c75efadec3a67ee8c835f8cf53f2a829eaade26cc8f9dfc60a36f5',
  '274079b86e43497370602287c15cbee97871a0530bd196dacf8ba0c758466e12')   # Hank Coat of packages 1.0, 1.0.1 and a withdrawn 1.1
# The mod loader. Moving cloth needs one that reads mods\loose\...\stream. The one in the VicePeds download doesn't.
$loaderName = 'vicerpf_mods.dll'; $loaderSum = '39d4168ec53962440be1646e64f3c86f225d43780ff1a9c368ae4d6e8a11580a'   # official v0.2.6
$loaderGood = @($loaderSum, '16e38cc67bef19b324ff9493ecbf9af4e2be0d38d78164de951ebe27ca143424')                       # and v0.2.7
$loaderCrash = @('2726fcc232bed54659b34a2b39702d8ca5a6cbfeb3ddfaee63c2ecf7b0229473', '525e9577c5acf8c3c684839bbc1cc7c98d0941414545eeddd3ce821baecc4062',
  'e4d6ed852ab97eef9cec891f29a19dd342445b5a404b7e5f0015e3ff0d7bd7c5')                  # v0.2.2 to v0.2.4: loose models crash the game under VODKA

$exe = Get-Program $Vodka 'vodka.exe' 'Folder of VODKA (it holds vodka.exe)'
$Vodka = Split-Path -Parent $exe
$mods = Join-Path $Vodka 'mods'; $chars = "$mods\Custom Characters"; $own = "$mods\loose\HankCloth"; $stream = "$own\stream"
$loader = "$mods\$loaderName"; $loaderKept = "$mods\$loaderName.before-hank"; $places = "$chars\loader\places.txt"
$targets = [ordered]@{ "$chars\$character" = $sums[$character] }
foreach ($n in $cloths3) { $targets["$stream\$n"] = $sums[$n] }
$targets["$stream\$map"] = $ourMapSum

function Get-LoaderState {
  if (-not (Test-Path -LiteralPath $loader)) { return 'missing' }
  $s = Get-Sum $loader
  if ($loaderGood -contains $s) { return 'good' }
  if ($loaderCrash -contains $s) { return 'old' }
  $text = [Text.Encoding]::GetEncoding(28591).GetString([IO.File]::ReadAllBytes($loader))
  if ($text.Contains('vicerpf_stream_files')) { return 'unknown' }
  return 'no cloth'
}
function Get-Place([string]$file) {
  if (Test-Path -LiteralPath $file) { foreach ($l in [IO.File]::ReadAllLines($file)) { if ($l -like "jason`t*") { return $l.Substring(6) } } }
  return ''
}
function Set-Place([string]$who) {
  $lines = @("jason`t$who")
  if (Test-Path -LiteralPath $places) { $lines += @([IO.File]::ReadAllLines($places) | Where-Object { $_ -and $_ -notlike "jason`t*" }) }
  [void](New-Item -ItemType Directory -Force -Path (Split-Path -Parent $places))
  [IO.File]::WriteAllText($places, (($lines -join "`r`n") + "`r`n"), (New-Object Text.UTF8Encoding($false)))
}

if ($What -eq 'check') {
  $bad = 0
  function Show($ok, $good, $wrong) { if ($ok) { Write-Host "OK    $good" -ForegroundColor Green } else { $script:bad++; Write-Host "WRONG $wrong" -ForegroundColor Red } }
  foreach ($t in $targets.Keys) {
    $there = Test-Path -LiteralPath $t
    Show ($there -and (Get-Sum $t) -eq $targets[$t]) (Split-Path -Leaf $t) $(if ($there) { "$t is another file" } else { "$t is missing. Run Install.cmd" })
  }
  $state = Get-LoaderState
  Show ($state -in 'good', 'unknown') "$loaderName can load moving cloth" "$loaderName is '$state': the cloth can't move. Run Install.cmd"
  Show ((Get-Place "$chars\loader\places-built.txt") -ne $character) "Hank isn't built into Jason's place without cloth" "VicePeds built Hank into Jason's place, and that copy has no moving cloth. See 'The cloth does not move' in README.md"
  $log = "$mods\vicerpf_mods.log"
  if (-not (Test-Path -LiteralPath $log)) { Write-Host 'The game has not been started with the mod loader yet. Start it once, then check again.' -ForegroundColor Yellow }
  elseif ((Test-Path -LiteralPath "$stream\$map") -and (Get-Item -LiteralPath $log).LastWriteTime -lt (Get-Item -LiteralPath "$stream\$map").CreationTime) {
    Write-Host 'The game has not been started since Hank was installed. Start it once and load your save, then check again.' -ForegroundColor Yellow }
  else {
    $fs = [IO.File]::Open($log, 'Open', 'Read', 'ReadWrite'); $text = (New-Object IO.StreamReader($fs)).ReadToEnd(); $fs.Close()
    foreach ($n in @($map) + $cloths3) {
      $said = @([regex]::Matches($text, "(?m)^stream .*\\HankCloth\\stream\\$([regex]::Escape($n)): (.*?)\s*$") | ForEach-Object { $_.Groups[1].Value })
      $yes = @($said -match '^(added|replaces|registered again)')
      Show ($yes.Count -gt 0) "the game loaded ${n}: $($yes[0])" "the last start of the game did not load $n$(if ($said) { ": $($said[-1])" }). Load a save before you check"
    }
  }
  if ($bad) { Write-Host "$bad thing(s) wrong." -ForegroundColor Red; exit 1 }
  Write-Host 'Nothing wrong found.' -ForegroundColor Green; exit 0
}

if (Get-Process -Name 'vodka', 'vodka-launcher' -ErrorAction SilentlyContinue) { Stop-Here 'close the game and the launcher first. Nothing was changed' }

if ($What -eq 'remove') {
  foreach ($t in $targets.Keys) {
    if (-not (Test-Path -LiteralPath $t)) { continue }
    $s = Get-Sum $t
    if ($s -ne $targets[$t] -and $earlier -notcontains $s) { Write-Host "left alone, not the file this package installed: $t" -ForegroundColor Yellow; continue }
    Remove-Item -LiteralPath $t; Write-Host "removed $t"
  }
  foreach ($d in $stream, $own) { if ((Test-Path -LiteralPath $d) -and -not (Get-ChildItem -LiteralPath $d -Force)) { Remove-Item -LiteralPath $d } }
  if ((Get-Place $places) -eq $character) { Set-Place ''; Write-Host 'Jason is himself again' }
  if (Test-Path -LiteralPath $loaderKept) {
    $loose = @(Get-ChildItem -LiteralPath "$mods\loose" -Recurse -File -ErrorAction SilentlyContinue)
    if ($loose.Count -or -not (Test-Path -LiteralPath $loader) -or (Get-Sum $loader) -ne $loaderSum) { Write-Host "$loaderName stays, other mods may need it. The old one is $loaderKept" -ForegroundColor Yellow }
    else { Move-Item -LiteralPath $loaderKept $loader -Force; Write-Host "put the old $loaderName back" }
  }
  Write-Host 'Hank Coat is removed. The character list is brought up to date at the next start of the game.' -ForegroundColor Green
  exit 0
}

# 1. everything is checked before the first file is written
foreach ($n in $sums.Keys) { if ((Get-Sum "$PSScriptRoot\files\$n") -ne $sums[$n]) { Stop-Here "files\$n is damaged; unpack the package again. Nothing was changed" } }
if ((Get-Sum "$PSScriptRoot\files\loader\$loaderName") -ne $loaderSum) { Stop-Here "files\loader\$loaderName is damaged; unpack the package again. Nothing was changed" }
foreach ($n in 'VicePeds.asi', 'CustomCharacters.dll') { if (-not (Test-Path -LiteralPath "$mods\$n")) { Stop-Here "$n is missing in $mods. Install VicePeds 1.0.6 first. Nothing was changed" } }
if ($mods -match '^[Gg]:') { Stop-Here 'VODKA is on drive G:, and moving cloth cannot be loaded from there. Move the VODKA folder to another drive. Nothing was changed' }
if ("$stream\$map".Length -gt 250) { Stop-Here 'the path of the VODKA folder is too long for the game. Move it, for example to C:\VODKA. Nothing was changed' }
if ((Get-Place "$chars\loader\places-built.txt") -eq $character) {
  Stop-Here ("VicePeds has built Hank into Jason's place, and that copy has no moving cloth. In the game open F3 > Jason and Lucia > Jason > Normal Jason, " +
    'close the game, wait for a minute, start and close the game once more, then run this again. Nothing was changed') }
foreach ($d in "$mods\loose", "$mods\stream") {
  if (Test-Path -LiteralPath $d) {
    $other = Get-ChildItem -LiteralPath $d -Recurse -Filter $map | Where-Object { $_.FullName -ne "$stream\$map" } | Select-Object -First 1
    if ($other) { Stop-Here "another mod already changes the game's cloth map: $($other.FullName). Nothing was changed" }
  }
}
foreach ($t in $targets.Keys) {
  if ((Test-Path -LiteralPath $t) -and ($s = Get-Sum $t) -ne $targets[$t] -and $earlier -notcontains $s) { Stop-Here "a different file is already there: $t. Nothing was changed" }
}
$Game = Split-Path -Parent (Get-Program $Game 'game_scarlett_master.exe' 'Folder of the game (it holds game_scarlett_master.exe)')
$Vicerpf = Get-Program $Vicerpf 'vicerpf.exe' 'Folder of vicerpf 0.15.0 (it holds vicerpf.exe)' @($PSScriptRoot)
$state = Get-LoaderState; $newLoader = $false
if ($state -eq 'unknown') { Write-Host "Your $loaderName is a version this package was not tested with. It should work." -ForegroundColor Yellow }
elseif ($state -ne 'good') {
  Write-Host ''
  Write-Host $(switch ($state) { 'missing' { "There is no $loaderName in your mods folder." } 'old' { "Your $loaderName is an old version that crashes with moving cloth." }
      default { "Your $loaderName is the one from the VicePeds download. It cannot load moving cloth." } }) -ForegroundColor Yellow
  Write-Host "This package holds the official version 0.2.6 (github.com/0x000NULL/vicerpf-modloader). It also does all that VicePeds needs."
  if ($state -ne 'missing') { Write-Host "Your old file is kept as $loaderName.before-hank." }
  if (-not (Get-Answer $ReplaceLoader 'Put version 0.2.6 in?')) { Stop-Here "without it Hank's coat and tails cannot move. Nothing was changed" }
  $newLoader = $true
}

# 2. the game's own cloth map, read from this computer's game, with one entry added
$tmp = Join-Path ([IO.Path]::GetTempPath()) ('hank-' + [guid]::NewGuid()); [void](New-Item -ItemType Directory $tmp)
try {
  [IO.File]::WriteAllText("$tmp\names.txt", "packs`nbase`nsecondary_motion`ncharacters_secondary_motion_asset_map`n")
  $env:VICERPF_NAMES = "$tmp\names.txt"
  $p = Start-Process -FilePath $Vicerpf -WorkingDirectory $Game -NoNewWindow -Wait -PassThru -RedirectStandardOutput "$tmp\map" -RedirectStandardError "$tmp\err" -ArgumentList @(
    '--exe', 'game_scarlett_master.exe', 'cat', '--loose', "packs.rpf/packs/base/secondary_motion/characters_secondary_motion_asset_map.rpf/$map")
  if ($p.ExitCode) { Stop-Here ("$Vicerpf could not read the game. It must be version 0.15.0 from github.com/0x000NULL/vicerpf, not the one inside the VicePeds Importer. Nothing was changed. It said: " + (Get-Content -LiteralPath "$tmp\err" -Raw)) }
  if ((Get-Sum "$tmp\map") -ne $gameMapSum) { Stop-Here 'the cloth map of this game version is not the one of 1.0.2.1. Hank was only tested with that version. Nothing was changed' }
  $raw = [IO.File]::ReadAllBytes("$tmp\map")
} finally { Remove-Item -LiteralPath $tmp -Recurse -Force }

$model = [Convert]::ToUInt64('ffcdfa60346f2e94', 16)                                      # Hank Coat's model
$cloths = '55cdc859ab24eb54', 'a95ece3b4aa59c15', '11c71fb3f094cf3c'                      # left tail, right tail, coat
$shapes = 'fd4c1601bcdb6bb3', '0867bc262a063c85'                                           # the game's shapes of a man's body
$base = [uint64]0x50000000; $head = 16
$b = New-Object 'System.Collections.Generic.List[byte]'; $b.AddRange($raw)
while (($b.Count - $head) % 16) { $b.Add(0) }
$list = $b.Count - $head
$b.AddRange([BitConverter]::GetBytes([uint32]($cloths.Count + 8 * $shapes.Count)))
foreach ($h in $cloths + $shapes) { $b.AddRange([BitConverter]::GetBytes([Convert]::ToUInt64($h, 16))) }
while (($b.Count - $head) % 16) { $b.Add(0) }
$d = $b.ToArray()
$groups = [BitConverter]::ToUInt32($d, $head + 0x10); $count = [BitConverter]::ToUInt32($d, $head + 0x14)
$at = [int]([BitConverter]::ToUInt64($d, $head + 0x18) - $base)
$start = [int](($model -shr 7) -band [uint64]($groups - 1)); $row = -1
for ($k = 0; $k -lt $groups -and $row -lt 0; $k++) {
  $g = $head + $at + 0x210 * (($start + $k) % $groups)
  for ($s = 0; $s -lt 16; $s++) { if ($d[$g + $s] -eq 0x80) { $row = $g + 16 + 32 * $s; $d[$g + $s] = [byte]($model -band [uint64]0x7F); break } }
}
if ($row -lt 0) { Stop-Here 'no room in the cloth map' }
[BitConverter]::GetBytes($model).CopyTo($d, $row); [BitConverter]::GetBytes([uint64]($base + $list)).CopyTo($d, $row + 24)
[BitConverter]::GetBytes([uint32]($count + 1)).CopyTo($d, $head + 0x14)
$size = [BitConverter]::ToUInt32($d, 8)
$low = [uint32]($size -band 15); [BitConverter]::GetBytes([uint32](($d.Length - $head) -bor $low)).CopyTo($d, 8)
$h = [Security.Cryptography.SHA256]::Create()
$made = -join ($h.ComputeHash($d) | ForEach-Object { $_.ToString('x2') })
if ($made -ne $ourMapSum) { Stop-Here "the new cloth map is not the tested one ($made)" }

# 3. write
[void](New-Item -ItemType Directory -Force -Path $chars, $stream)
if ($newLoader) {
  if ((Test-Path -LiteralPath $loader) -and -not (Test-Path -LiteralPath $loaderKept)) { Copy-Item -LiteralPath $loader $loaderKept }
  Copy-Item -LiteralPath "$PSScriptRoot\files\loader\$loaderName" $loader -Force
  if ((Get-Sum $loader) -ne $loaderSum) { Stop-Here "not written correctly: $loader" }
  Write-Host "added $loader (version 0.2.6)"
}
Copy-Item -LiteralPath "$PSScriptRoot\files\$character" $chars -Force
foreach ($n in $cloths3) { Copy-Item -LiteralPath "$PSScriptRoot\files\$n" $stream -Force }
[IO.File]::WriteAllBytes("$stream\$map", $d)
foreach ($t in $targets.Keys) { if ((Get-Sum $t) -ne $targets[$t]) { Stop-Here "not written correctly: $t" }; Write-Host "added $t" }
Write-Host ''
Write-Host 'Always Hank: whenever you are Jason, VicePeds turns you into Hank after about 3 seconds. Also after a save, a load and a respawn.'
if (Get-Answer $Always 'Do you want that?') { Set-Place $character; Write-Host 'Jason is Hank from the next start of the game.' }
elseif ((Get-Place $places) -eq $character) { Set-Place '' }
Write-Host ''
Write-Host 'Hank Coat is installed. Start the game, press F3 and open Custom Characters.' -ForegroundColor Green
Write-Host 'If the coat does not move, run Check.cmd after the game has been started once.'
