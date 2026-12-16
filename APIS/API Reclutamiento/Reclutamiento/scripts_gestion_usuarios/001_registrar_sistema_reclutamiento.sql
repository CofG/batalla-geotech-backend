/*
Registra el sistema RECLUTAMIENTO dentro de Gestión de Usuarios.

SOLO INSERTA DATOS (filas). No cambia la estructura de ninguna tabla dbo.* ni el código
de la API de Gestión de Usuarios. Es idempotente: se puede ejecutar varias veces.

Qué crea:
  1. dbo.sistemas  -> RECLUTAMIENTO
  2. dbo.roles     -> "Administrador" (reclutador / RR. HH.) y "Candidato", del sistema RECLUTAMIENTO
  3. dbo.usuario_roles_sistema -> el usuario $(ADMIN_EMAIL) pasa a ser Administrador en RECLUTAMIENTO
  4. Cuenta de servicio "svc_reclutamiento" (dbo.usuarios) con el rol "Servicio Reclutamiento"
     del sistema GESTION_USUARIOS, que solo tiene: USUARIOS.VER/CREAR/EDITAR, SISTEMAS.VER, ROLES.VER.
     La usa la API de Reclutamiento para registrar candidatos a través de la API de Gestión de Usuarios
     (POST /api/usuarios exige un token con USUARIOS.CREAR y un candidato nuevo aún no tiene token).

Ejecutar (sqlcmd), pasando el hash bcrypt de la contraseña de la cuenta de servicio:
  sqlcmd -S <servidor> -E -C -d BatallaProd -f 65001 -i 001_registrar_sistema_reclutamiento.sql ^
         -v ADMIN_EMAIL="admin@gmail.com" SVC_PASSWORD_HASH="$2b$12$..."
La contraseña en texto plano va solo en Reclutamiento/.env (USUARIOS_API_SERVICIO_PASSWORD).
*/
SET NOCOUNT ON;
SET XACT_ABORT ON;

BEGIN TRY
    BEGIN TRANSACTION;

    DECLARE @sis_rec INT, @sis_gu INT, @rol_admin INT, @rol_cand INT, @rol_svc INT, @admin_id INT, @svc_id INT;

    -- 1) Sistema RECLUTAMIENTO
    SELECT @sis_rec = sistema_id FROM sistemas WHERE codigo = 'RECLUTAMIENTO';
    IF @sis_rec IS NULL
    BEGIN
        INSERT INTO sistemas (codigo, nombre, descripcion, activo, created_at, updated_at)
        VALUES ('RECLUTAMIENTO', N'Reclutamiento y Selección', N'Portal de convocatorias y postulaciones', 1, GETDATE(), GETDATE());
        SET @sis_rec = SCOPE_IDENTITY();
    END;

    -- 2) Roles del sistema RECLUTAMIENTO
    SELECT @rol_admin = rol_id FROM roles WHERE sistema_id = @sis_rec AND nombre = 'Administrador';
    IF @rol_admin IS NULL
    BEGIN
        INSERT INTO roles (sistema_id, nombre, descripcion, activo, created_at, updated_at)
        VALUES (@sis_rec, 'Administrador', N'Reclutador / RR. HH.: gestiona convocatorias, postulaciones y usuarios', 1, GETDATE(), GETDATE());
        SET @rol_admin = SCOPE_IDENTITY();
    END;

    SELECT @rol_cand = rol_id FROM roles WHERE sistema_id = @sis_rec AND nombre = 'Candidato';
    IF @rol_cand IS NULL
    BEGIN
        INSERT INTO roles (sistema_id, nombre, descripcion, activo, created_at, updated_at)
        VALUES (@sis_rec, 'Candidato', N'Postulante: ve convocatorias y postula', 1, GETDATE(), GETDATE());
        SET @rol_cand = SCOPE_IDENTITY();
    END;

    -- 3) El administrador indicado también administra RECLUTAMIENTO
    SELECT @admin_id = usuario_id FROM usuarios WHERE email = LOWER('$(ADMIN_EMAIL)');
    IF @admin_id IS NULL
        THROW 50001, 'No existe en dbo.usuarios el correo indicado en ADMIN_EMAIL.', 1;

    IF EXISTS (SELECT 1 FROM usuario_roles_sistema WHERE usuario_id = @admin_id AND sistema_id = @sis_rec)
        UPDATE usuario_roles_sistema SET rol_id = @rol_admin, updated_at = GETDATE()
        WHERE usuario_id = @admin_id AND sistema_id = @sis_rec;
    ELSE
        INSERT INTO usuario_roles_sistema (usuario_id, sistema_id, rol_id, created_at, updated_at)
        VALUES (@admin_id, @sis_rec, @rol_admin, GETDATE(), GETDATE());

    -- 4) Rol mínimo para la cuenta de servicio, en GESTION_USUARIOS
    SELECT @sis_gu = sistema_id FROM sistemas WHERE codigo = 'GESTION_USUARIOS';
    IF @sis_gu IS NULL
        THROW 50002, 'No existe el sistema GESTION_USUARIOS.', 1;

    SELECT @rol_svc = rol_id FROM roles WHERE sistema_id = @sis_gu AND nombre = 'Servicio Reclutamiento';
    IF @rol_svc IS NULL
    BEGIN
        INSERT INTO roles (sistema_id, nombre, descripcion, activo, created_at, updated_at)
        VALUES (@sis_gu, 'Servicio Reclutamiento', N'Cuenta técnica de la API de Reclutamiento: registra candidatos', 1, GETDATE(), GETDATE());
        SET @rol_svc = SCOPE_IDENTITY();
    END;

    INSERT INTO rol_permisos (rol_id, permiso_id, created_at)
    SELECT @rol_svc, p.permiso_id, GETDATE()
    FROM permisos p
    JOIN modulos m ON m.modulo_id = p.modulo_id
    WHERE m.sistema_id = @sis_gu
      AND (   (m.codigo = 'USUARIOS' AND p.accion IN ('VER', 'CREAR', 'EDITAR'))
           OR (m.codigo IN ('SISTEMAS', 'ROLES') AND p.accion = 'VER'))
      AND NOT EXISTS (SELECT 1 FROM rol_permisos rp WHERE rp.rol_id = @rol_svc AND rp.permiso_id = p.permiso_id);

    -- Cuenta de servicio
    SELECT @svc_id = usuario_id FROM usuarios WHERE username = 'svc_reclutamiento';
    IF @svc_id IS NULL
    BEGIN
        INSERT INTO usuarios (username, nombre, email, password_hash, activo, created_at, updated_at)
        VALUES ('svc_reclutamiento', N'Servicio API Reclutamiento', 'svc_reclutamiento@sistema.local',
                '$(SVC_PASSWORD_HASH)', 1, GETDATE(), GETDATE());
        SET @svc_id = SCOPE_IDENTITY();
    END
    ELSE
        UPDATE usuarios SET password_hash = '$(SVC_PASSWORD_HASH)', activo = 1, updated_at = GETDATE()
        WHERE usuario_id = @svc_id;

    IF EXISTS (SELECT 1 FROM usuario_roles_sistema WHERE usuario_id = @svc_id AND sistema_id = @sis_gu)
        UPDATE usuario_roles_sistema SET rol_id = @rol_svc, updated_at = GETDATE()
        WHERE usuario_id = @svc_id AND sistema_id = @sis_gu;
    ELSE
        INSERT INTO usuario_roles_sistema (usuario_id, sistema_id, rol_id, created_at, updated_at)
        VALUES (@svc_id, @sis_gu, @rol_svc, GETDATE(), GETDATE());

    COMMIT TRANSACTION;
    PRINT 'Sistema RECLUTAMIENTO, roles y cuenta de servicio listos.';
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
