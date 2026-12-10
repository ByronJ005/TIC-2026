# Spec Delta

## MODIFIED Requirements

### Requirement: Edición de rutas generales
El sistema DEBE (SHALL) permitir editar una ruta general. Si tiene cooperativas, turnos o frecuencias asociados, en cualquier estado incluso históricos, el Origen y el Destino DEBEN quedar bloqueados en la interfaz y el backend DEBE rechazar cualquier intento de modificarlos.

#### Scenario: CP-78 Editar todos los campos sin asociaciones
- **GIVEN** que el Administrador abre la edición de una ruta general sin cooperativas, turnos ni frecuencias asociados
- **WHEN** modifica cualquier campo, incluyendo Origen y Destino, con datos válidos y confirma
- **THEN** el sistema actualiza la ruta, regenera el prefijo del nombre si cambió Origen o Destino y muestra "Ruta actualizada exitosamente"

#### Scenario: CP-79 Restringir Origen y Destino con asociaciones (PENDIENTE)
- **GIVEN** que el Administrador abre la edición de una ruta general con cooperativas, turnos o frecuencias asociados
- **WHEN** visualiza el formulario
- **THEN** el sistema presenta Origen y Destino deshabilitados, permite modificar los demás campos y al guardar muestra "Ruta actualizada exitosamente"

#### Scenario: Modificación de Origen o Destino rechazada por la API
- **GIVEN** una ruta general con cooperativas, turnos o frecuencias asociados
- **WHEN** se envía a la API una actualización que cambia el Origen o el Destino
- **THEN** el backend rechaza la operación indicando que no pueden modificarse porque la ruta tiene asociaciones

### Requirement: Desactivación y reactivación de rutas generales
La desactivación DEBE (SHALL) ser lógica. Al desactivar una ruta adoptada, el sistema DEBE desactivar en cascada las adopciones de las cooperativas sin eliminar información, cancelar los turnos futuros con motivo `RUTA_DESACTIVADA` y desactivar las frecuencias activas de todas las cooperativas afectadas, notificar por correo y dentro de la aplicación a sus administradores activos y registrar la auditoría con un evento por cooperativa. La reactivación NO DEBE reactivar las adopciones. Con un turno en curso, la desactivación normal DEBE impedirse.

#### Scenario: CP-80 Desactivar sin cooperativas asociadas
- **GIVEN** una ruta general "Activa" que ninguna cooperativa adoptó
- **WHEN** el Administrador selecciona "Desactivar" y confirma
- **THEN** el sistema actualiza el estado a "Inactiva", muestra "Ruta desactivada exitosamente" y registra la acción en la auditoría

#### Scenario: CP-81 Desactivar una ruta adoptada (PENDIENTE)
- **GIVEN** una ruta general activa adoptada por una o más cooperativas, con turnos futuros y frecuencias
- **WHEN** el Administrador selecciona "Desactivar" y confirma el diálogo que advierte el número de turnos y reservas afectados
- **THEN** el sistema desactiva la ruta y sus adopciones sin eliminar información, cancela los turnos futuros, desactiva las frecuencias, envía correo y notificación in-app a los administradores activos de las cooperativas afectadas y registra la auditoría

#### Scenario: CP-82 Reactivar una ruta general inactiva
- **GIVEN** una ruta general "Inactiva"
- **WHEN** el Administrador selecciona "Activar" y confirma
- **THEN** el sistema actualiza el estado a "Activa", muestra "Ruta activada exitosamente" y mantiene inactivas las adopciones hasta que cada cooperativa las habilite

### Requirement: Enlace con turnos y reservas
El sistema DEBE (SHALL) verificar viajes y reservas mediante el guard documentado. Con el módulo de Turnos disponible, la verificación DEBE devolver los turnos activos futuros reales de la ruta y su historial de turnos y frecuencias; la parte de Reservas DEBE seguir devolviendo vacío hasta que exista ese módulo.

#### Scenario: Verificación sin módulos de turnos y reservas
- **GIVEN** una ruta que nunca tuvo turnos ni frecuencias
- **WHEN** se desactiva la ruta
- **THEN** la verificación no encuentra viajes ni reservas activos y la desactivación continúa

#### Scenario: Verificación con turnos futuros
- **GIVEN** una ruta con turnos futuros
- **WHEN** se desactiva la ruta
- **THEN** la verificación informa el número de turnos afectados para el modal de confirmación

## ADDED Requirements

### Requirement: Suspensión temporal de rutas generales
El Administrador General SHALL poder suspender y levantar la suspensión de una ruta general con motivo obligatorio y fecha estimada de fin opcional. La suspensión afecta a todas las cooperativas adoptantes: oculta la ruta para nuevas frecuencias y turnos `EXTRA`, bloquea nuevas programaciones sobre la ruta, pasa sus turnos futuros `PROGRAMADO` a `PENDIENTE_REPROGRAMACION` (`SUSPENSION_RUTA`), se audita con un evento por cooperativa y notifica a los administradores activos de cada una. Si tiene `fecha_estimada_fin`, la suspensión se considera terminada automáticamente a las `00:00` (hora Ecuador) de dicha fecha.

#### Scenario: Suspender una ruta general
- **WHEN** el Administrador General suspende una ruta general adoptada por varias cooperativas indicando motivo
- **THEN** los turnos futuros de todas las cooperativas pasan a `PENDIENTE_REPROGRAMACION`, se audita un evento por cooperativa y se notifica a sus administradores activos

#### Scenario: Rol no autorizado
- **WHEN** un usuario sin rol `ADMIN_GENERAL` intenta suspender una ruta general
- **THEN** el sistema responde HTTP 403
