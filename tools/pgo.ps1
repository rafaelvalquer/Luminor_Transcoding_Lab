$ErrorActionPreference='Stop'
Set-Location (Join-Path $PSScriptRoot '..')
function Run([string]$Exe,[string[]]$ArgsList) { & $Exe @ArgsList; if($LASTEXITCODE -ne 0){throw "Falha PGO em $Exe (codigo $LASTEXITCODE)"} }
if(!(Test-Path 'build/validation.json')){throw 'Execute setup.bat antes do PGO.'}
$gcc=Get-Command gcc.exe -ErrorAction SilentlyContinue
$roots=@($env:LUMINOR_MINGW_BIN);if($gcc){$roots+=(Split-Path $gcc.Source -Parent)}
$roots+=@('C:\tools\mingw64\bin','C:\msys64\ucrt64\bin')
$root=$roots|Where-Object {$_ -and (Test-Path (Join-Path $_ 'gcc.exe')) -and (Test-Path (Join-Path $_ 'g++.exe'))}|Select-Object -First 1
if(!$root){throw 'GCC nao encontrado'}
$env:Path="$root;$env:Path"
$cm=(Get-Command cmake.exe -ErrorAction Stop).Source;$ninja=(Get-Command ninja.exe -ErrorAction Stop).Source
$py=Get-Command py -ErrorAction SilentlyContinue;if($py){$python=$py.Source;$pyargs=@('-3')}else{$python=(Get-Command python -ErrorAction Stop).Source;$pyargs=@()}
# Dedicated and fresh directory; never delete results or vendor.
$build=Join-Path (Get-Location) 'build-pgo';$data=Join-Path (Get-Location) 'pgo-data'
if(Test-Path $build){Remove-Item -Recurse -Force $build};if(Test-Path $data){Remove-Item -Recurse -Force $data};New-Item -ItemType Directory -Path $data | Out-Null
$common=@('-S','.','-B',$build,'-G','Ninja','-DCMAKE_BUILD_TYPE=Release','-DLAB_BUILD_MATRIX=OFF',"-DCMAKE_C_COMPILER=$(Join-Path $root 'gcc.exe')","-DCMAKE_CXX_COMPILER=$(Join-Path $root 'g++.exe')","-DCMAKE_MAKE_PROGRAM=$ninja","-DLAB_PGO_DIR=$data")
Run $cm ($common+@('-DLAB_PGO_GENERATE=ON','-DLAB_PGO_USE=OFF'))
Run $cm @('--build',$build,'--target','lab-pgo','--parallel','4')
$exe=Join-Path $build 'bin/lab-pgo.exe'
Run $exe @('--backend','baseline','--calls','128','--workers','1','--seconds','15','--warmup','2','--mode','throughput','--direction','both','--law','pcma','--audio','synthetic')
Run $exe @('--backend','baseline','--calls','128','--workers','1','--seconds','10','--warmup','2','--mode','throughput','--direction','both','--law','pcmu','--audio','silence')
Run $cm ($common+@('-DLAB_PGO_GENERATE=OFF','-DLAB_PGO_USE=ON'))
Run $cm @('--build',$build,'--target','lab-pgo','--parallel','4')
Copy-Item $exe 'build/bin/lab-pgo.exe' -Force
Run $python ($pyargs+@('tools/verify.py'))
Write-Host 'PGO: verifique a validacao antes de selecionar no painel (reinicie o servidor).' -ForegroundColor Green
