# Generado por bench/armar_tareas_more_itertools.py. Recibe la carpeta de trabajo.
# 0 = resuelta, 1 = no resuelta (fallan las pruebas ocultas), 2 = regresion (fallan las que ya existian).
param([Parameter(Mandatory)][string]$Trabajo)
Copy-Item -Recurse -Force (Join-Path $PSScriptRoot 'pruebas_ocultas\*') $Trabajo
function Probar([string[]]$Pruebas) {
    $err = Join-Path $env:TEMP "foreman-verificar-$PID.txt"
    $p = Start-Process python -ArgumentList (@('-m', 'unittest') + $Pruebas) -WorkingDirectory $Trabajo `
        -NoNewWindow -PassThru -RedirectStandardError $err
    $null = $p.Handle  # sin esto PowerShell 5.1 pierde el codigo de salida
    if (-not $p.WaitForExit(300000)) { $p.Kill(); return 1 }  # una solucion que se cuelga no esta resuelta
    Remove-Item $err -ErrorAction SilentlyContinue
    return $p.ExitCode
}
if ((Probar @('tests.test_more.BucketTests.test_in_does_not_add_key', 'tests.test_more.BucketTests.test_getitem_miss_does_not_add_key', 'tests.test_more.BucketTests.test_in_does_not_add_key_with_validator', 'tests.test_more.BucketTests.test_keys_are_only_those_seen')) -ne 0) { exit 1 }
if ((Probar @()) -ne 0) { exit 2 }
exit 0
