$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
function Run-Native { param([string]$Exe,[string[]]$ArgsList) & $Exe @ArgsList; if ($LASTEXITCODE -ne 0) { throw "Falha em $Exe (codigo $LASTEXITCODE)" } }
$gcc = Get-Command gcc.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
$roots = @($env:LUMINOR_MINGW_BIN)
if ($gcc) { $roots += (Split-Path $gcc.Source -Parent) }
$roots += @('C:\tools\mingw64\bin','C:\msys64\ucrt64\bin')
$root = $roots | Where-Object { $_ -and (Test-Path (Join-Path $_ 'gcc.exe')) -and (Test-Path (Join-Path $_ 'g++.exe')) } | Select-Object -First 1
if (!$root) { throw 'GCC/G++ nao encontrados. Configure LUMINOR_MINGW_BIN com a pasta bin do WinLibs ou MSYS2.' }
$root = (Resolve-Path $root).Path
$env:Path = "$root;$env:Path"
function Find-Tool([string]$name) {
    $cmd = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd) { return $cmd.Source }
    throw "Ferramenta ausente: $name. Instale CMake/Ninja por uma fonte autorizada e adicione ao PATH."
}
$cmexe = Find-Tool 'cmake.exe'
$ninja = Find-Tool 'ninja.exe'
$py = Get-Command py -ErrorAction SilentlyContinue
if ($py) { $python = $py.Source; $pyargs = @('-3') } else { $python = (Get-Command python -ErrorAction Stop).Source; $pyargs=@() }
Write-Host "GCC: $root | CMake: $cmexe | Ninja: $ninja"
if(Test-Path 'build/CMakeCache.txt') { if(!(Select-String -Path 'build/CMakeCache.txt' -Pattern '^CMAKE_GENERATOR:INTERNAL=Ninja$' -Quiet)){throw 'Build antigo usa outro gerador. Renomeie a pasta build e execute novamente.'} }
if(Test-Path 'build/validation.json'){Remove-Item 'build/validation.json'}
Run-Native $python ($pyargs + @('tools/prepare.py'))
Run-Native $cmexe @('-S','.','-B','build','-G','Ninja','-DCMAKE_BUILD_TYPE=Release',"-DCMAKE_C_COMPILER=$(Join-Path $root 'gcc.exe')","-DCMAKE_CXX_COMPILER=$(Join-Path $root 'g++.exe')","-DCMAKE_MAKE_PROGRAM=$ninja")
$jobs = 4
if ($env:LUMINOR_BUILD_JOBS -match '^[1-9][0-9]?$') { $jobs = [Math]::Min(32,[int]$env:LUMINOR_BUILD_JOBS) }
Run-Native $cmexe @('--build','build','--parallel',"$jobs")
Run-Native $python ($pyargs + @('tools/verify.py'))
Write-Host 'Preparacao concluida. Abra start.bat.' -ForegroundColor Green
