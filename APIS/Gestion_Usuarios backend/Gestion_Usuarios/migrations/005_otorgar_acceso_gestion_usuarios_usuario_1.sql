/*
Otorga al usuario 1 acceso administrativo completo a Gestión de Usuarios.
La migración es idempotente: puede ejecutarse más de una vez.
*/
SET NOCOUNT ON;
SET XACT_ABORT ON;

BEGIN TRY
    BEGIN TRANSACTION;

    DECLARE @usuario_id INT = 1;
    DECLARE @sistema_id INT;
    DECLARE @rol_id INT;

    IF NOT EXISTS (SELECT 1 FROM usuarios WHERE usuario_id = @usuario_id)
    BEGIN
        THROW 50001, 'No existe el usuario con usuario_id = 1.', 1;
    END;

    SELECT @sistema_id = sistema_id
    FROM sistemas
    WHERE codigo = 'GESTION_USUARIOS';

    IF @sistema_id IS NULL
    BEGIN
        INSERT INTO sistemas (codigo, nombre, descripcion, activo, created_at, updated_at)
        VALUES (
            'GESTION_USUARIOS',
            N'Gestión de Usuarios',
            N'Administración central de usuarios, roles y permisos',
            1,
            GETDATE(),
            GETDATE()
        );

        SET @sistema_id = SCOPE_IDENTITY();
    END
    ELSE
    BEGIN
        UPDATE sistemas
        SET activo = 1, updated_at = GETDATE()
        WHERE sistema_id = @sistema_id AND activo = 0;
    END;

    SELECT @rol_id = rol_id
    FROM roles
    WHERE sistema_id = @sistema_id
      AND nombre = 'Administrador';

    IF @rol_id IS NULL
    BEGIN
        INSERT INTO roles (sistema_id, nombre, descripcion, activo, created_at, updated_at)
        VALUES (@sistema_id, 'Administrador', N'Acceso total a Gestión de Usuarios', 1, GETDATE(), GETDATE());

        SET @rol_id = SCOPE_IDENTITY();
    END
    ELSE
    BEGIN
        UPDATE roles
        SET activo = 1, updated_at = GETDATE()
        WHERE rol_id = @rol_id AND activo = 0;
    END;

    DECLARE @modulos TABLE (
        codigo VARCHAR(100) NOT NULL,
        nombre NVARCHAR(100) NOT NULL
    );

    INSERT INTO @modulos (codigo, nombre)
    VALUES
        ('USUARIOS', N'Usuarios'),
        ('ROLES', N'Roles'),
        ('SISTEMAS', N'Sistemas'),
        ('MODULOS', N'Módulos'),
        ('PERMISOS', N'Permisos');

    INSERT INTO modulos (sistema_id, codigo, nombre, activo, created_at, updated_at)
    SELECT @sistema_id, origen.codigo, origen.nombre, 1, GETDATE(), GETDATE()
    FROM @modulos AS origen
    WHERE NOT EXISTS (
        SELECT 1
        FROM modulos AS existente
        WHERE existente.sistema_id = @sistema_id
          AND existente.codigo = origen.codigo
    );

    UPDATE modulo
    SET modulo.activo = 1,
        modulo.updated_at = GETDATE()
    FROM modulos AS modulo
    INNER JOIN @modulos AS origen ON origen.codigo = modulo.codigo
    WHERE modulo.sistema_id = @sistema_id
      AND modulo.activo = 0;

    DECLARE @acciones TABLE (accion VARCHAR(50) NOT NULL);
    INSERT INTO @acciones (accion)
    VALUES ('VER'), ('CREAR'), ('EDITAR'), ('ELIMINAR');

    INSERT INTO permisos (modulo_id, accion, descripcion, activo, created_at, updated_at)
    SELECT
        modulo.modulo_id,
        accion.accion,
        CONCAT(N'Gestión de Usuarios: ', modulo.nombre, N' - ', accion.accion),
        1,
        GETDATE(),
        GETDATE()
    FROM modulos AS modulo
    CROSS JOIN @acciones AS accion
    WHERE modulo.sistema_id = @sistema_id
      AND NOT EXISTS (
          SELECT 1
          FROM permisos AS existente
          WHERE existente.modulo_id = modulo.modulo_id
            AND existente.accion = accion.accion
      );

    UPDATE permiso
    SET permiso.activo = 1,
        permiso.updated_at = GETDATE()
    FROM permisos AS permiso
    INNER JOIN modulos AS modulo ON modulo.modulo_id = permiso.modulo_id
    INNER JOIN @acciones AS accion ON accion.accion = permiso.accion
    WHERE modulo.sistema_id = @sistema_id
      AND permiso.activo = 0;

    INSERT INTO rol_permisos (rol_id, permiso_id, created_at)
    SELECT @rol_id, permiso.permiso_id, GETDATE()
    FROM permisos AS permiso
    INNER JOIN modulos AS modulo ON modulo.modulo_id = permiso.modulo_id
    WHERE modulo.sistema_id = @sistema_id
      AND NOT EXISTS (
          SELECT 1
          FROM rol_permisos AS existente
          WHERE existente.rol_id = @rol_id
            AND existente.permiso_id = permiso.permiso_id
      );

    IF EXISTS (
        SELECT 1
        FROM usuario_roles_sistema
        WHERE usuario_id = @usuario_id
          AND sistema_id = @sistema_id
    )
    BEGIN
        UPDATE usuario_roles_sistema
        SET rol_id = @rol_id,
            updated_at = GETDATE()
        WHERE usuario_id = @usuario_id
          AND sistema_id = @sistema_id;
    END
    ELSE
    BEGIN
        INSERT INTO usuario_roles_sistema (
            usuario_id,
            sistema_id,
            rol_id,
            created_at,
            updated_at
        )
        VALUES (@usuario_id, @sistema_id, @rol_id, GETDATE(), GETDATE());
    END;

    COMMIT TRANSACTION;

    PRINT 'El usuario 1 ya tiene acceso administrativo completo a GESTION_USUARIOS.';
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0
        ROLLBACK TRANSACTION;

    THROW;
END CATCH;
