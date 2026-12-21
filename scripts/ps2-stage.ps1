#requires -Version 7.4
param([Parameter(Mandatory)][long]$Sequence,[Parameter(Mandatory)][string]$Version,[switch]$SignBeta)
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$true
$os=Split-Path $PSScriptRoot
$parent=Split-Path $os
$site=Join-Path $parent Adega-Website
$manager=Join-Path $parent Adega/Adega.ps1
if ($Sequence -lt 2) {throw 'Reserva uma sequência global nova.'}
foreach ($channel in 'stable','beta','development') {
    $file=Join-Path $site "public/updates/$channel/manifest.json"
    if (Test-Path $file) {
        $manifest=Get-Content $file -Raw | ConvertFrom-Json
        $payload=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($manifest.manifest)) | ConvertFrom-Json
        if ($Sequence -le $payload.sequence) {throw 'Sequência já usada.'}
    }
}
python -I -B "$os/scripts/deploy.py" source
$target=if($SignBeta){'beta'}else{'system'}
& $manager release $target -Sequence $Sequence -Version $Version -Parts os -Notes 'PlayStation 2 em Jogar, biblioteca local, capas, favoritos e regresso à ADEGA.'
