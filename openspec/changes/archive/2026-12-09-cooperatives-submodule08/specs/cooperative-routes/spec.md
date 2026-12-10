# Spec Delta

## MODIFIED Requirements

### Requirement: Interruptor Activa/Inactiva de rutas generales adoptadas
El administrador DEBE (SHALL) poder activar o desactivar una ruta general adoptada. Solo PUEDE reactivarla si la ruta general sigue activa. Si tiene turnos futuros o reservas activas, DEBE mostrarse un modal de confirmación con el número de turnos y reservas afectados; al confirmar, los turnos futuros de esa ruta para la cooperativa pasan a `CANCELADO` y sus frecuencias activas a `INACTIVA`, notificando a los usuarios afectados. Con un turno en curso, la desactivación normal DEBE impedirse.

#### Scenario: CP-88 Deshabilitar una ruta general adoptada
- **GIVEN** una ruta general adoptada "Activa" sin turnos ni reservas activas
- **WHEN** el Administrador cambia el interruptor a "Inactiva"
- **THEN** el sistema actualiza el estado para la cooperativa, muestra "Ruta desactivada exitosamente" y conserva la asociación

#### Scenario: CP-89 Deshabilitar con turnos o reservas activas (PENDIENTE)
- **GIVEN** una ruta con turnos futuros o pasajes reservados
- **WHEN** el Administrador cambia el interruptor a "Inactiva" y confirma el modal con el número de turnos y reservas afectados
- **THEN** el sistema desactiva la ruta, cancela sus turnos futuros con motivo `RUTA_DESACTIVADA`, desactiva sus frecuencias y notifica a los usuarios afectados por correo y dentro de la aplicación

#### Scenario: Ruta con turno en curso
- **GIVEN** una ruta adoptada con un turno en curso
- **WHEN** el Administrador intenta desactivarla con la vía normal
- **THEN** el sistema impide la operación y ofrece solo la vía de emergencia

#### Scenario: CP-90 Reactivar una ruta general adoptada
- **GIVEN** una ruta general adoptada "Inactiva" cuya ruta general sigue activa
- **WHEN** el Administrador cambia el interruptor a "Activa"
- **THEN** el sistema actualiza el estado a "Activa" y muestra "Ruta activada exitosamente"

#### Scenario: CP-91 Impedir reactivar si la ruta general está inactiva
- **GIVEN** una ruta general adoptada desactivada porque el Administrador General desactivó la ruta general
- **WHEN** el Administrador intenta cambiar el interruptor a "Activa"
- **THEN** el sistema impide la operación y muestra "La ruta general se encuentra desactivada por la administración del terminal"

### Requirement: Edición de rutas específicas
El administrador DEBE (SHALL) poder editar sus rutas específicas. Si tienen turnos o frecuencias asociados, en cualquier estado, incluso históricos, Origen y Destino DEBEN quedar bloqueados en la interfaz y el backend DEBE rechazar su modificación.

#### Scenario: CP-94 Editar una ruta específica
- **GIVEN** que el Administrador abre la edición de una ruta de "Mis rutas"
- **WHEN** modifica campos permitidos con datos válidos y confirma
- **THEN** el sistema actualiza la ruta y muestra "Ruta actualizada exitosamente"

#### Scenario: Ruta con historial de turnos o frecuencias
- **GIVEN** una ruta específica cuyos únicos turnos son `FINALIZADO` o `CANCELADO`, o que solo tiene una frecuencia `INACTIVA`
- **WHEN** el Administrador intenta modificar su Origen o Destino
- **THEN** la interfaz los muestra deshabilitados y el backend rechaza el cambio

### Requirement: Activación y desactivación de rutas específicas
El administrador DEBE (SHALL) poder desactivar y reactivar sus rutas específicas. Con turnos futuros o reservas activas DEBE exigirse confirmación con el número de turnos y reservas afectados; al confirmar, los turnos futuros pasan a `CANCELADO` (`RUTA_DESACTIVADA`), las frecuencias activas a `INACTIVA` y se notifica a los afectados. Con un turno en curso, la desactivación normal DEBE impedirse.

#### Scenario: CP-95 Desactivar una ruta específica
- **GIVEN** una ruta de "Mis rutas" "Activa" sin turnos ni reservas activas
- **WHEN** el Administrador selecciona "Desactivar" y confirma
- **THEN** el sistema actualiza el estado a "Inactiva", muestra "Ruta desactivada exitosamente" y conserva su información

#### Scenario: Desactivar con turnos futuros
- **GIVEN** una ruta específica con turnos futuros y frecuencias activas
- **WHEN** el Administrador confirma el modal que informa los turnos y reservas afectados
- **THEN** los turnos futuros pasan a `CANCELADO`, las frecuencias a `INACTIVA` y se registra la auditoría

#### Scenario: CP-96 Reactivar una ruta específica
- **GIVEN** una ruta de "Mis rutas" "Inactiva"
- **WHEN** el Administrador selecciona "Activar" y confirma
- **THEN** el sistema actualiza el estado a "Activa" y muestra "Ruta activada exitosamente"

## ADDED Requirements

### Requirement: Suspensión temporal de rutas de la cooperativa
El administrador SHALL poder suspender y levantar la suspensión de sus rutas específicas, indicando motivo obligatorio y fecha estimada de fin opcional. Mientras la suspensión esté vigente, la ruta conserva su estado activo, no aparece en el selector para crear frecuencias ni turnos `EXTRA`, no admite nuevas programaciones ni asignaciones, y sus turnos futuros `PROGRAMADO` pasan a `PENDIENTE_REPROGRAMACION` con causa `SUSPENSION_RUTA`. Si tiene `fecha_estimada_fin`, la suspensión se considera levantada automáticamente a las `00:00` (hora Ecuador) de dicha fecha.

#### Scenario: Suspender una ruta específica
- **WHEN** el administrador suspende una ruta propia con motivo y fecha estimada de fin
- **THEN** la ruta queda marcada como suspendida, sus turnos futuros pasan a `PENDIENTE_REPROGRAMACION` y se registra la auditoría

#### Scenario: Suspender una ruta ajena
- **WHEN** un `ADMIN_COOPERATIVA` intenta suspender una ruta de otra cooperativa
- **THEN** el sistema responde HTTP 403
