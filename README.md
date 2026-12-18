# Backend – Reclutamiento BATALLA GEOTECH

Dos APIs en Python (FastAPI) sobre SQL Server:

| API | Carpeta | Puerto | Para qué sirve |
|---|---|---|---|
| Gestión de Usuarios | `APIS/Gestion_Usuarios backend` | 8003 | Usuarios, contraseñas, roles y sistemas |
| Reclutamiento | `APIS/API Reclutamiento` | 3001 | Vacantes, postulaciones, documentos y pruebas psicométricas |

Reclutamiento depende de Gestión de Usuarios: el login y los roles (`Administrador`, `Candidato`) se validan allí. Las dos usan la misma base de datos; las tablas de Reclutamiento van en el esquema `reclutamiento`.

## Contenido
- `APIS/`: las dos APIs en Python, que son las que usa la página.
- `server.ts`, `config/`, `controllers/`, `db/`, `middlewares/`, `repositories/`, `routes/`, `services/`, `utils/`, `errors.ts`: backend anterior en Node, que se deja como referencia.
- `MANUAL_DE_IMPLEMENTACION.md`: guía de la API de Reclutamiento.
- `Informe_pruebas_psicometricas.pdf`: informe de los cambios y las pruebas, con capturas.

## Requisitos
- Python 3.12 o superior
- SQL Server y ODBC Driver 18 for SQL Server
- `sqlcmd` (para los scripts SQL)

Los comandos son para PowerShell y parten de la carpeta raíz del repositorio.

## 1. Base de datos
Crea una base vacía en SQL Server, por ejemplo `BatallaProd`.

## 2. Configurar (una vez)
Copia cada `.env.example` como `.env` en la misma carpeta y completa los valores:
```powershell
Copy-Item "APIS\Gestion_Usuarios backend\Gestion_Usuarios\.env.example" "APIS\Gestion_Usuarios backend\Gestion_Usuarios\.env"
Copy-Item "APIS\API Reclutamiento\Reclutamiento\.env.example" "APIS\API Reclutamiento\Reclutamiento\.env"
```
- En los dos: cambia `SERVIDOR` y `BASE` en la línea de la base de datos.
- Gestión: pon una clave larga en `JWT_SECRET_KEY`.
- Reclutamiento: pon una contraseña larga en `USUARIOS_API_SERVICIO_PASSWORD`.

Los `.env` no se suben al repositorio.

## 3. Instalar (una vez)
```powershell
cd "APIS\Gestion_Usuarios backend"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
cd "..\API Reclutamiento"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
cd ..\..
```

## 4. Encender Gestión de Usuarios (terminal 1)
```powershell
cd "APIS\Gestion_Usuarios backend"
.\.venv\Scripts\python.exe -m uvicorn Gestion_Usuarios.app.main:app --reload --port 8003
```
Sus tablas se crean solas.

## 5. Datos iniciales (una vez por base de datos)
a) En http://127.0.0.1:8003/docs usa `POST /api/autenticacion/configurar-inicial` para crear el usuario administrador.

b) Genera el hash de la contraseña que pusiste en `USUARIOS_API_SERVICIO_PASSWORD`:
```powershell
& "APIS\API Reclutamiento\.venv\Scripts\python.exe" -c "import bcrypt; print(bcrypt.hashpw(b'TU_CONTRASEÑA_DE_SERVICIO', bcrypt.gensalt()).decode())"
```

c) Ejecuta los dos scripts (cambia `SERVIDOR`, `BASE`, el correo del paso a y el hash del paso b; usa comillas simples):
```powershell
sqlcmd -S "SERVIDOR" -E -C -d BASE -f 65001 -i "APIS\Gestion_Usuarios backend\Gestion_Usuarios\migrations\005_otorgar_acceso_gestion_usuarios_usuario_1.sql"
sqlcmd -S "SERVIDOR" -E -C -d BASE -f 65001 -i "APIS\API Reclutamiento\Reclutamiento\scripts_gestion_usuarios\001_registrar_sistema_reclutamiento.sql" -v ADMIN_EMAIL='CORREO_ADMIN' SVC_PASSWORD_HASH='HASH_GENERADO'
```
El segundo registra el sistema RECLUTAMIENTO, sus roles, da el rol Administrador al correo indicado y crea la cuenta de servicio `svc_reclutamiento`. Solo inserta datos.

## 6. Encender Reclutamiento (terminal 2)
```powershell
cd "APIS\API Reclutamiento"
.\.venv\Scripts\python.exe -m uvicorn Reclutamiento.app.main:app --reload --port 3001
```
Sus tablas y migraciones (`Reclutamiento/migrations`) se aplican solas al arrancar.

## 7. Frontend
El frontend envía `/api` a `http://localhost:3001`. En su `.env`:
```
VITE_DEV_API_PROXY=http://localhost:3001
```
Luego `npm run dev` y entra a http://localhost:5173.

## Direcciones
| Qué | URL |
|---|---|
| Docs Gestión de Usuarios | http://127.0.0.1:8003/docs |
| Docs Reclutamiento | http://127.0.0.1:3001/docs |
| Página | http://localhost:5173 |

Para probar en `/docs`: haz login en `POST /api/auth/login`, copia el `token`, pulsa **Authorize** y pégalo.

## Pruebas psicométricas
El backend calcula los puntajes; ignora los que envíe el frontend.
- **Mini-IPIP:** suma cada rasgo (4 a 20, nivel Bajo/Medio/Alto) y el total sobre 100.
- **Juicio Situacional:** +2, +1 o 0 por MEJOR y PEOR (máx. 20), con la clave editada por el admin o la de referencia. No permite la misma opción como MEJOR y PEOR.

Más detalle en `MANUAL_DE_IMPLEMENTACION.md`.
