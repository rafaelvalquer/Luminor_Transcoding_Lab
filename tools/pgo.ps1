param(
    [ValidateRange(1, 32)][int]$Jobs = 4,
    [ValidateRange(1, 3600)][int]$TrainingSeconds = 3,
    [string]$TrainingWav
)
$ErrorActionPreference='Stop'
$voice = if ($TrainingWav) { (Resolve-Path -LiteralPath $TrainingWav).Path }
Set-Location (Join-Path $PSScriptRoot '..')
function Run([string]$Exe,[string[]]$ArgsList) { & $Exe @ArgsList; if($LASTEXITCODE -ne 0){throw "Falha PGO em $Exe (codigo $LASTEXITCODE)"} }
if(!(Test-Path 'build/validation.json')){throw 'Execute setup.bat antes do PGO.'}
$gcc=Get-Command gcc.exe -ErrorAction SilentlyContinue
$roots=@($env:LUMINOR_MINGW_BIN);if($gcc){$roots+=(Split-Path $gcc.Source -Parent)}
$roots+=@('C:\tools\mingw64\bin','C:\msys64\ucrt64\bin')
$root=$roots|Where-Object {$_ -and (Test-Path (Join-Path $_ 'gcc.exe')) -and (Test-Path (Join-Path $_ 'g++.exe'))}|Select-Object -First 1
if(!$root){throw 'GCC nao encontrado'}
$env:Path="$root;$env:Path"
$py=Get-Command py -ErrorAction SilentlyContinue;if($py){$python=$py.Source;$pyargs=@('-3')}else{$python=(Get-Command python -ErrorAction Stop).Source;$pyargs=@()}
$runDir = Join-Path (Get-Location) ('build-pgo/run-' + [Guid]::NewGuid().ToString('N'))
$matrixArgs = @('tools/compiler_matrix.py', '--work-dir', $runDir, '--family', 'baseline', '--variant', 'pgo',
    '--jobs', "$Jobs", '--train-seconds', "$TrainingSeconds", '--cc', (Join-Path $root 'gcc.exe'),
    '--cxx', (Join-Path $root 'g++.exe'))
if ($voice) { $matrixArgs += @('--training-wav', $voice) }
Run $python ($pyargs + $matrixArgs)
Copy-Item -LiteralPath (Join-Path $runDir 'build/bin/lab-baseline-pgo.exe') -Destination 'build/bin/lab-pgo.exe' -Force
Run $python ($pyargs+@('tools/verify.py'))
Write-Host 'PGO: verifique a validacao antes de selecionar no painel (reinicie o servidor).' -ForegroundColor Green
