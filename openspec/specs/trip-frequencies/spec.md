# trip-frequencies Specification

## Purpose

Permite al Administrador de Cooperativa definir plantillas recurrentes de salida (frecuencias) sobre rutas elegibles de su cooperativa, con horario, días, vigencia, categoría (`NORMAL` sin recargo o `VIP` con recargo obligatorio), como base para generar turnos.

## Requirements

### Requirement: Acceso y pertenencia en frecuencias
El sistema SHALL permitir gestionar frecuencias únicamente a usuarios con rol `ADMIN_COOPERATIVA` de una cooperativa activa, validando la pertenencia con la cooperativa del usuario autenticado e ignorando IDs de cooperativa enviados por el cliente. Con la cooperativa desactivada SHALL permitir solo lectura propia y MUST rechazar escrituras con HTTP 403.

#### Scenario: Rol no autorizado
- **WHEN** un usuario sin rol `ADMIN_COOPERATIVA` invoca cualquier operación sobre frecuencias
- **THEN** el sistema responde HTTP 403 sin ejecutar la operación

#### Scenario: Frecuencia de otra cooperativa
- **WHEN** un `ADMIN_COOPERATIVA` intenta consultar o modificar una frecuencia de otra cooperativa
- **THEN** el sistema responde HTTP 403 y registra el intento rechazado en auditoría

#### Scenario: Escritura con cooperativa desactivada
- **WHEN** el administrador de una cooperativa desactivada intenta crear o editar una frecuencia
- **THEN** el sistema responde HTTP 403 y conserva los datos sin cambios

### Requirement: Rutas elegibles para frecuencias
El sistema SHALL aceptar frecuencias únicamente sobre rutas específicas activas de la cooperativa o rutas generales adoptadas y activas por ella, que tengan precio vigente, tiempo estimado definido y no estén suspendidas efectivamente (una suspensión con `fecha_estimada_fin` termina automáticamente a las `00:00` hora Ecuador de dicha fecha). Cualquier otra ruta MUST rechazarse con el motivo correspondiente y MUST NOT mostrarse en el selector de rutas del formulario.

#### Scenario: Ruta de otra cooperativa o no adoptada
- **WHEN** el administrador registra una frecuencia sobre una ruta específica ajena o una ruta general no adoptada
- **THEN** el sistema rechaza la operación indicando el motivo y registra el intento en auditoría

#### Scenario: Ruta sin precio o suspendida
- **WHEN** el administrador registra una frecuencia sobre una ruta sin precio vigente o suspendida
- **THEN** el sistema rechaza la operación indicando que la ruta no admite frecuencias

### Requirement: Frecuencia de hora fija
El sistema SHALL permitir registrar una frecuencia en modo `HORA_FIJA` con una hora de salida `HH:MM` entre `00:00` y `23:59`, al menos un día de la semana, vigencia, categoría (`NORMAL` sin recargo o `VIP` con recargo obligatorio). La frecuencia MUST nacer en estado `ACTIVA`.

#### Scenario: Registro de hora fija
- **WHEN** el administrador registra una frecuencia `HORA_FIJA` a las `20:00` de lunes a domingo con vigencia desde hoy y categoría `NORMAL`
- **THEN** el sistema la crea `ACTIVA`, muestra "Frecuencia registrada exitosamente", la añade al listado y registra la auditoría

### Requirement: Frecuencia por intervalo
El sistema SHALL permitir registrar una frecuencia en modo `INTERVALO` con `hora_inicio`, `hora_fin` inclusiva dentro del mismo día e `intervalo_minutos` múltiplo de 5 entre 10 y 120, exigiendo `hora_fin >= hora_inicio + intervalo_minutos` (al menos dos salidas). MUST informar la cantidad de salidas diarias resultantes.

#### Scenario: Registro por intervalo
- **WHEN** el administrador registra una frecuencia `INTERVALO` de `05:00` a `21:00` cada 15 minutos todos los días
- **THEN** el sistema la crea e indica que producirá 65 salidas diarias

#### Scenario: Intervalo inválido
- **WHEN** el administrador ingresa un intervalo no múltiplo de 5, fuera de 10–120, o una hora de fin menor a `hora_inicio + intervalo`
- **THEN** el sistema impide guardar e identifica el campo y el motivo

### Requirement: Días, vigencia, categoría y recargo de la frecuencia
El sistema SHALL exigir al menos un día de la semana, `vigente_desde` no anterior a hoy (hora Ecuador) al crear y `vigente_hasta` opcional mayor o igual a `vigente_desde`. La categoría SHALL ser `NORMAL` (por defecto) o `VIP`. En categoría `NORMAL` MUST NOT admitirse tarifas de recargo (selector oculto); en categoría `VIP` MUST exigirse seleccionar una tarifa activa de tipo `RECARGO` de la propia cooperativa.

#### Scenario: Datos inválidos de frecuencia
- **WHEN** el administrador no selecciona ningún día, usa una vigencia final anterior a la inicial, envía recargo en categoría `NORMAL`, omite el recargo en categoría `VIP` o elige una tarifa que no es `RECARGO` activa de su cooperativa
- **THEN** el sistema impide guardar e identifica cada campo con su motivo

### Requirement: Unicidad de frecuencias activas
El sistema MUST rechazar una frecuencia activa idéntica a otra de la misma cooperativa (misma ruta, modo, horario o rango, intervalo, días y categoría). Frecuencias con horarios solapados que no sean idénticas SHALL permitirse.

#### Scenario: Frecuencia duplicada
- **WHEN** el administrador registra una frecuencia idéntica a una activa existente
- **THEN** el sistema impide el registro e indica que la frecuencia ya existe

#### Scenario: Rangos que comparten el borde
- **WHEN** el administrador registra `05:00–09:00` y `09:00–17:00` para la misma ruta
- **THEN** el sistema permite ambas frecuencias

### Requirement: Edición, estados y baja lógica de frecuencias
El sistema SHALL manejar los estados `ACTIVA` e `INACTIVA` sin eliminación física y permitir editar una frecuencia en cualquier estado repitiendo las validaciones. Editar o desactivar una frecuencia MUST NOT modificar los turnos ya generados. Al desactivar una frecuencia, la interfaz SHALL presentar un modal de confirmación informando que la desactivación no alterará turnos existentes y que deberá cancelarlos individualmente si lo necesita. La ruta de una frecuencia que ya generó turnos MUST NOT ser editable en interfaz ni backend.

#### Scenario: Desactivar sin afectar turnos
- **WHEN** el administrador solicita desactivar una frecuencia activa que ya generó turnos futuros y confirma el modal informativo
- **THEN** la frecuencia pasa a `INACTIVA`, no participa en nuevas generaciones y sus turnos permanecen sin cambios

#### Scenario: Cambiar la ruta con turnos generados
- **WHEN** el administrador intenta cambiar la ruta de una frecuencia que ya generó al menos un turno
- **THEN** la interfaz mantiene la ruta en solo lectura y el backend rechaza el cambio

### Requirement: Listado y filtros de frecuencias
El sistema SHALL listar solo las frecuencias de la cooperativa del usuario con ruta (origen → destino), modo, horario o rango con intervalo, días, vigencia, categoría, recargo, estado y salidas diarias estimadas, y permitir filtrar por ruta, modo, categoría y estado, mostrando un mensaje informativo sin coincidencias.

#### Scenario: Filtrar frecuencias
- **WHEN** el administrador aplica filtros por ruta, modo, categoría o estado
- **THEN** el sistema muestra solo las frecuencias propias que cumplen los criterios

### Requirement: Auditoría de frecuencias
El sistema SHALL auditar bajo el módulo `TURNOS` toda creación, edición, activación y desactivación de frecuencias, incluidos intentos rechazados o fallidos, con usuario, rol, cooperativa, fecha y hora, acción, entidad, resultado, motivo y valores anterior y nuevo, sin datos sensibles.

#### Scenario: Intento rechazado
- **WHEN** se rechaza una operación sobre una frecuencia por validación o permisos
- **THEN** el sistema registra un evento de auditoría con resultado rechazado y el motivo
