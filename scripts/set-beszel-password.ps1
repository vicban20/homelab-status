# Pide la contrasena del usuario de solo lectura de Beszel y la guarda en la configuracion local.
# La contrasena se escribe en esta ventana (no se muestra) y nunca pasa por el repositorio ni por ningun chat.
param(
    [Parameter(Mandatory = $true)][string]$Config
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $Config)) { throw "No existe el archivo de configuracion." }

$segura = Read-Host 'Contrasena del usuario de solo lectura de Beszel' -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($segura)
try { $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }

$texto = [IO.File]::ReadAllText($Config, [Text.Encoding]::UTF8)
$datos = $texto | ConvertFrom-Json
if (-not $datos.beszel) { throw "La configuracion no tiene la seccion 'beszel'." }
$datos.beszel.password = $plain

# UTF-8 sin BOM, para que Python lo lea sin problemas.
$json = $datos | ConvertTo-Json -Depth 10
[IO.File]::WriteAllText($Config, $json, (New-Object Text.UTF8Encoding($false)))
Write-Output 'Contrasena guardada en la configuracion local.'
