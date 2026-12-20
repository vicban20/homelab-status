# Registra (o reemplaza) la tarea programada que arranca la pagina de estado al iniciar sesion.
# Mismo patron que las otras tareas del homelab: al iniciar sesion, nivel limitado, sin ventana.
# No necesita permisos de administrador. Se puede volver a ejecutar sin problema.
param(
    [Parameter(Mandatory = $true)][string]$Python,
    [Parameter(Mandatory = $true)][string]$Repo,
    [Parameter(Mandatory = $true)][string]$Config,
    [string]$TaskName = 'Homelab - Estado'
)

$ErrorActionPreference = 'Stop'
# El nombre real de la cuenta. Por SSH las variables de dominio valen WORKGROUP y no sirven.
$usuario = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$script = Join-Path $Repo 'scripts\run-status.ps1'
$argumentos = '--headless C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe -NoProfile -ExecutionPolicy Bypass -File "{0}" -Python "{1}" -Repo "{2}" -Config "{3}"' -f $script, $Python, $Repo, $Config

$accion = New-ScheduledTaskAction -Execute 'C:\Windows\System32\conhost.exe' -Argument $argumentos
$disparador = New-ScheduledTaskTrigger -AtLogOn -User $usuario
$ajustes = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId $usuario -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $TaskName -Action $accion -Trigger $disparador `
    -Settings $ajustes -Principal $principal -Force | Out-Null
Write-Output "Tarea '$TaskName' registrada."
