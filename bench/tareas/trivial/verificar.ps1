# Recibe la carpeta de trabajo. 0 = resuelta, 1 = no resuelta (2 queda para regresiones).
param([Parameter(Mandatory)][string]$Trabajo)
$f = Join-Path $Trabajo 'hola.txt'
if ((Test-Path $f) -and ((Get-Content $f -Raw).Trim() -eq 'hola')) { exit 0 }
exit 1
