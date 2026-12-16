# Manual de implementación – API de Reclutamiento

La API de Reclutamiento (carpeta `APIS/API Reclutamiento`) **depende de la API de Gestión de Usuarios**: los usuarios, contraseñas y roles se validan allí. Sus propias tablas se crean en el esquema `reclutamiento` de la misma base de datos.

Todos los comandos se ejecutan en PowerShell, partiendo de la carpeta `backend`.

## Requisitos
- Python 3.12 o superior
- ODBC Driver 18 for SQL Server
- SQL Server con la base de datos ya creada
- API de Gestión de Usuarios funcionando (puerto 8003)

## 1. Instalar dependencias (una vez)
Crea el entorno de Python e instala las librerías de la API.
```powershell
cd "APIS\API Reclutamiento"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 2. Crear el archivo `.env` (una vez)
Crea `APIS\API Reclutamiento\Reclutamiento\.env` con este contenido y reemplaza los valores en MAYÚSCULAS:
```
RECLUTAMIENTO_DATABASE_URL=mssql+pyodbc://@SERVIDOR/BASE_DE_DATOS?driver=ODBC+Driver+18+for+SQL+Server&trusted_connection=yes&TrustServerCertificate=yes
USUARIOS_API_URL=http://127.0.0.1:8003
USUARIOS_API_SERVICIO_USUARIO=svc_reclutamiento
USUARIOS_API_SERVICIO_PASSWORD=CONTRASEÑA_CUENTA_SERVICIO
ENTORNO=desarrollo
APP_URL=http://localhost:5173
AUTO_CREATE_TABLES=true
```
- `USUARIOS_API_SERVICIO_PASSWORD`: inventa una contraseña larga; se usa en el paso 3.
- `AUTO_CREATE_TABLES=true`: la API crea sus tablas al arrancar. Si prefieren crearlas a mano, pongan `false` y ejecuten `Reclutamiento\migrations\001_esquema_inicial.sql` en la base.
- No subir este archivo al repositorio (contiene contraseñas).

## 3. Registrar Reclutamiento en Gestión de Usuarios (una vez por base de datos)
Crea el sistema RECLUTAMIENTO, sus roles (Administrador y Candidato), le da el rol Administrador al correo indicado y crea la cuenta de servicio que la API usa para registrar candidatos. Solo inserta datos; no modifica las tablas existentes.

a) Genera el hash de la contraseña que pusiste en `USUARIOS_API_SERVICIO_PASSWORD`:
```powershell
.\.venv\Scripts\python.exe -c "import bcrypt; print(bcrypt.hashpw(b'CONTRASEÑA_CUENTA_SERVICIO', bcrypt.gensalt()).decode())"
```
b) Ejecuta el script con ese hash y el correo del administrador (debe existir en Gestión de Usuarios):
```powershell
sqlcmd -S "SERVIDOR" -E -C -d BASE_DE_DATOS -f 65001 -i "Reclutamiento\scripts_gestion_usuarios\001_registrar_sistema_reclutamiento.sql" -v ADMIN_EMAIL="CORREO_ADMIN" SVC_PASSWORD_HASH="HASH_GENERADO"
```

## 4. Ejecutar
Cada API en su propia terminal. Levanta primero Gestión de Usuarios y después Reclutamiento.
```powershell
# Gestión de Usuarios (puerto 8003)
cd "APIS\Gestion_Usuarios backend"
.\.venv\Scripts\python.exe -m uvicorn Gestion_Usuarios.app.main:app --reload --port 8003

# Reclutamiento (puerto 3001)
cd "APIS\API Reclutamiento"
.\.venv\Scripts\python.exe -m uvicorn Reclutamiento.app.main:app --reload --port 3001
```
Documentación de la API: http://127.0.0.1:3001/docs

## 5. Conectar la página
El frontend ya envía `/api` al puerto 3001. Solo ejecútenlo en otra terminal y entren a http://localhost:5173:
```powershell
cd ..\frontend
npm run dev
```
Si la API corre en otro puerto o servidor, cambien `VITE_DEV_API_PROXY` en el `.env` del frontend.
