# API de Gestión de Usuarios y Roles

Ejecute desde la raíz del repositorio:

```powershell
$env:GESTION_USUARIOS_DATABASE_URL = "sqlite:///./gestion_usuarios.db" # prueba rápida
$env:JWT_SECRET_KEY = "una-clave-secreta-larga"
.\.venv\Scripts\python.exe -m uvicorn Gestion_Usuarios.app.main:app --reload --port 8003
```

Primero cree el administrador con `POST /api/auth/bootstrap`. Esta ruta se bloquea definitivamente al existir el primer usuario. Después use `POST /api/auth/login` con `identificador` (correo corporativo o username) y `password`; envíe el token como `Authorization: Bearer <token>`.

El servicio usa `bcrypt` para las contraseñas y `python-jose` para firmar y validar JWT. No implementa OAuth2: los correos corporativos son únicamente la identidad de acceso y no necesitan ese protocolo.

## Accesos para varios sistemas

Ejecute `migrations/002_accesos_multi_sistema.sql`. El administrador crea sistemas, registra permisos (por ejemplo, `OBRAS.LEER`) y los asigna a un rol. Finalmente asigna un rol al usuario dentro de cada sistema. `GET /api/mi-acceso` devuelve los sistemas, roles y permisos del usuario autenticado.

La documentación interactiva queda disponible en `/docs`. Para SQL Server, copie `.env.example` a `.env`, complete la conexión y ejecute `migrations/001_crear_roles_usuarios.sql` (entonces use `AUTO_CREATE_TABLES=false`).
