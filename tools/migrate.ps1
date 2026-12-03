$ErrorActionPreference='Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$old = Read-Host 'Caminho da pasta da v0.1 (ex.: C:\Projetos\Luminor_Transcoding_Lab)'
$old = $old.Trim('"')
if(!(Test-Path (Join-Path $old 'native/bench.cpp'))){throw 'Pasta anterior nao encontrada.'}
$old=(Resolve-Path $old).Path
if($old -eq (Get-Location).Path){throw 'Escolha a pasta antiga, nao a pasta atual.'}
New-Item -ItemType Directory -Path 'vendor','results','datasets' -Force | Out-Null
$base=Join-Path $old 'vendor/bcg729-baseline'
$archive=Join-Path $old 'vendor/bcg729.zip'
if((Test-Path (Join-Path $base 'src/encoder.c')) -and !(Test-Path 'vendor/bcg729-baseline')){Copy-Item $base 'vendor/bcg729-baseline' -Recurse;Write-Host 'Fonte baseline copiada. Nao sera preciso baixar novamente.'}
if((Test-Path $archive) -and !(Test-Path 'vendor/bcg729.zip')){Copy-Item $archive 'vendor/bcg729.zip'}
foreach($name in @('results','datasets')){
 $source=Join-Path $old $name
 if(Test-Path $source){Get-ChildItem -File $source | Where-Object {($_.Extension -eq '.json' -and $name -eq 'results') -or ($_.Extension -eq '.wav' -and $name -eq 'datasets')} | ForEach-Object { $dest=Join-Path $name $_.Name;if(!(Test-Path $dest)){Copy-Item $_.FullName $dest}}}
}
Write-Host 'Migracao concluida. Build antigo e candidato antigo NAO foram copiados. Execute start.bat.' -ForegroundColor Green
