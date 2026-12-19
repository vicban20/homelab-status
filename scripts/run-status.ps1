# Arranca la pagina de estado y la vuelve a levantar si se cierra.
# Se ejecuta solo al iniciar sesion (tarea "Homelab - Estado"), mismo patron que los otros servicios.
# Registro del arranque: arranque.log, en la misma carpeta que la configuracion (fuera del repositorio).
param(
    [Parameter(Mandatory = $true)][string]$Python,
    [Parameter(Mandatory = $true)][string]$Repo,
    [Parameter(Mandatory = $true)][string]$Config,
    [int]$RetrySeconds = 15
)

$carpeta = Split-Path -Parent $Config
$registro = Join-Path $carpeta 'arranque.log'
$salida = Join-Path $carpeta 'ultima-salida.log'
$errores = Join-Path $carpeta 'ultimo-error.log'

function Escribir-Registro([string]$texto) {
    "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $texto" | Out-File -FilePath $registro -Append -Encoding utf8
}

$env:PYTHONIOENCODING = 'utf-8'

while ($true) {
    if ((Test-Path -LiteralPath $registro) -and (Get-Item -LiteralPath $registro).Length -gt 2MB) {
        Move-Item -LiteralPath $registro -Destination "$registro.anterior" -Force
    }
    Escribir-Registro 'Arrancando la pagina de estado'
    $argumentos = '-m homelab_status --config "{0}"' -f $Config
    $proceso = Start-Process -FilePath $Python -ArgumentList $argumentos -WorkingDirectory $Repo `
        -WindowStyle Hidden -Wait -PassThru -RedirectStandardOutput $salida -RedirectStandardError $errores
    Escribir-Registro ("La pagina de estado se cerro (codigo {0}); reintento en {1} s" -f $proceso.ExitCode, $RetrySeconds)
    if ((Test-Path -LiteralPath $errores) -and (Get-Item -LiteralPath $errores).Length -gt 0) {
        Get-Content -LiteralPath $errores -Tail 5 -Encoding utf8 | ForEach-Object { Escribir-Registro "  error: $_" }
    }
    Start-Sleep -Seconds $RetrySeconds
}
