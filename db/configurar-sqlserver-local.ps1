# Prepara SQL Server Express en esta PC para el sistema de reclutamiento.
# Uso (PowerShell COMO ADMINISTRADOR, desde la carpeta del proyecto):
#   powershell -ExecutionPolicy Bypass -File backend\db\configurar-sqlserver-local.ps1
#
# Hace:
#   1. Instala SQL Server 2022 Express si no está (winget).
#   2. Activa TCP en el puerto 1433 y el inicio de sesión con usuario/contraseña SQL.
#   3. Crea la base y el usuario que figuran en backend\.env (SQLSERVER_DB, SQLSERVER_USER, SQLSERVER_PASSWORD).
#   4. Deja backend\.env apuntando a localhost.
# Las tablas NO se crean aquí: las crea el backend al iniciar (npm run dev).

param([switch]$SoloBase)  # -SoloBase: solo crea base/usuario y actualiza .env (sin pasos de administrador)

$ErrorActionPreference = 'Stop'
$backendDir = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $backendDir '.env'

function Read-EnvValue([string]$name) {
  if (-not (Test-Path $envFile)) { return $null }
  foreach ($line in [IO.File]::ReadAllLines($envFile)) {
    if ($line -match "^\s*$name\s*=\s*(.*)$") { return $matches[1].Trim().Trim('"') }
  }
  return $null
}

function Set-EnvValue([string]$name, [string]$value) {
  $lines = @()
  if (Test-Path $envFile) { $lines = [IO.File]::ReadAllLines($envFile) }
  $found = $false
  $lines = $lines | ForEach-Object { if ($_ -match "^\s*$name\s*=") { $found = $true; "$name=$value" } else { $_ } }
  if (-not $found) { $lines += "$name=$value" }
  [IO.File]::WriteAllLines($envFile, [string[]]$lines, (New-Object Text.UTF8Encoding $false))
}

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin -and -not $SoloBase) { throw 'Abre PowerShell como ADMINISTRADOR y vuelve a ejecutar este script.' }

if (-not (Test-Path $envFile)) { Copy-Item (Join-Path $backendDir '.env.example') $envFile }
$dbName = Read-EnvValue 'SQLSERVER_DB';       if (-not $dbName) { $dbName = 'Reclutamiento' }
$appUser = Read-EnvValue 'SQLSERVER_USER';    if (-not $appUser) { $appUser = 'reclutadmin' }
$appPass = Read-EnvValue 'SQLSERVER_PASSWORD'
if (-not $appPass) {
  # Sin contraseña: se genera una aleatoria y se guarda en backend\.env.
  $bytes = New-Object byte[] 18
  [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  $appPass = 'Rc' + ([Convert]::ToBase64String($bytes) -replace '[+/=]', 'x') + '9'
  Set-EnvValue 'SQLSERVER_PASSWORD' $appPass
  Write-Host 'Se generó una contraseña para la base y se guardó en backend\.env.'
}

# 1. Instalar SQL Server Express si no existe
if ($SoloBase) { Write-Host '1-2/4 Omitidos (-SoloBase).' }
elseif (-not (Get-Service 'MSSQL$SQLEXPRESS' -ErrorAction SilentlyContinue)) {
  Write-Host '1/4 Instalando SQL Server 2022 Express (tarda varios minutos)...'
  $ssei = Join-Path $env:TEMP 'SQL2022-SSEI-Expr.exe'
  if (-not (Test-Path $ssei)) {
    Invoke-WebRequest 'https://download.microsoft.com/download/29654887-7cde-4397-bba3-d7f087970845/SQL2022-SSEI-Expr.exe' -OutFile $ssei -UseBasicParsing
  }
  $setup = Start-Process $ssei -ArgumentList '/Action=Install', '/MediaType=Core', '/Quiet', '/HideProgressBar', '/IAcceptSqlServerLicenseTerms', '/Language=en-US' -Wait -PassThru
  Write-Host "   Instalador terminó con código $($setup.ExitCode)"
  if (-not (Get-Service 'MSSQL$SQLEXPRESS' -ErrorAction SilentlyContinue)) { throw 'No se pudo instalar SQL Server Express.' }
} else { Write-Host '1/4 SQL Server Express ya está instalado.' }

# 2. TCP 1433 + autenticación mixta
if (-not $SoloBase) {
Write-Host '2/4 Activando TCP 1433 y usuarios SQL...'
$instKey = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Microsoft SQL Server\Instance Names\SQL').SQLEXPRESS
$base = "HKLM:\SOFTWARE\Microsoft\Microsoft SQL Server\$instKey\MSSQLServer"
Set-ItemProperty "$base" -Name LoginMode -Value 2
Set-ItemProperty "$base\SuperSocketNetLib\Tcp" -Name Enabled -Value 1
Set-ItemProperty "$base\SuperSocketNetLib\Tcp\IPAll" -Name TcpPort -Value '1433'
Set-ItemProperty "$base\SuperSocketNetLib\Tcp\IPAll" -Name TcpDynamicPorts -Value ''
Restart-Service 'MSSQL$SQLEXPRESS' -Force
Start-Sleep -Seconds 5
}

# 3. Base de datos y usuario
Write-Host "3/4 Creando la base '$dbName' y el usuario '$appUser'..."
$cn = New-Object System.Data.SqlClient.SqlConnection 'Server=localhost\SQLEXPRESS;Database=master;Integrated Security=True;TrustServerCertificate=True'
$cn.Open()
$cmd = $cn.CreateCommand()
$cmd.Parameters.AddWithValue('@db', $dbName) | Out-Null
$cmd.Parameters.AddWithValue('@login', $appUser) | Out-Null
$cmd.Parameters.AddWithValue('@pass', $appPass) | Out-Null
$cmd.CommandText = @"
DECLARE @q NVARCHAR(MAX);
IF DB_ID(@db) IS NULL BEGIN SET @q = N'CREATE DATABASE ' + QUOTENAME(@db); EXEC (@q); END;
IF SUSER_ID(@login) IS NULL
  SET @q = N'CREATE LOGIN ' + QUOTENAME(@login) + N' WITH PASSWORD = ' + QUOTENAME(@pass, '''') + N', CHECK_POLICY = OFF';
ELSE
  SET @q = N'ALTER LOGIN ' + QUOTENAME(@login) + N' WITH PASSWORD = ' + QUOTENAME(@pass, '''') + N', CHECK_POLICY = OFF';
EXEC (@q);
SET @q = N'USE ' + QUOTENAME(@db) + N';
  IF USER_ID(' + QUOTENAME(@login, '''') + N') IS NULL CREATE USER ' + QUOTENAME(@login) + N' FOR LOGIN ' + QUOTENAME(@login) + N';
  ALTER ROLE db_owner ADD MEMBER ' + QUOTENAME(@login) + N';';
EXEC (@q);
"@
$cmd.ExecuteNonQuery() | Out-Null
$cn.Close()

# 4. backend\.env apuntando a esta PC
Write-Host '4/4 Actualizando backend\.env...'
Set-EnvValue 'SQLSERVER_HOST' 'localhost'
Set-EnvValue 'SQLSERVER_PORT' '1433'
Set-EnvValue 'SQLSERVER_DB' $dbName
Set-EnvValue 'SQLSERVER_USER' $appUser
Set-EnvValue 'SQLSERVER_ENCRYPT' 'true'
Set-EnvValue 'SQLSERVER_TRUST_CERT' 'true'

Write-Host ''
Write-Host 'Listo. Ejecuta "npm run dev": las tablas y los datos de ejemplo se crean solos.'
