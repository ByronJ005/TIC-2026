# Cooperative Routes Specification

## Purpose

Permite al Administrador de cooperativa adoptar rutas generales activas y gestionar rutas específicas propias, aisladas por cooperativa, con control de estado y bloqueo cuando la cooperativa está desactivada.

## Requirements

### Requirement: Acceso y pertenencia por cooperativa
Solo los usuarios con rol `ADMIN_COOPERATIVA` DEBEN gestionar rutas de cooperativa y únicamente sobre su propia cooperativa. El backend DEBE validar la pertenencia con la cooperativa del usuario autenticado y NO DEBE confiar en IDs enviados por el frontend.

#### Scenario: CP-97 Impedir el acceso a rutas de otra cooperativa
- **GIVEN** que un Administrador de cooperativa intenta consultar por la URL una ruta específica de otra cooperativa
- **WHEN** el sistema valida la pertenencia del recurso
- **THEN** el sistema deniega el acceso y redirige al Administrador a la pantalla de Inicio

#### Scenario: Acceso a recurso ajeno por la API
- **GIVEN** un Administrador de cooperativa
- **WHEN** consulta, edita o desactiva por la API una ruta o adopción de otra cooperativa
- **THEN** el backend responde HTTP 403 sin exponer ni modificar información

### Requirement: Estructura de la pantalla de rutas
La pantalla DEBE dividirse en "Rutas generales" (rutas adoptadas) y "Mis rutas" (rutas específicas), cada una con su listado o un mensaje informativo si está vacía.

#### Scenario: CP-85 Visualizar las secciones
- **GIVEN** que el Administrador de cooperativa ingresa al submódulo "Rutas" de su cooperativa activa
- **WHEN** el sistema carga la pantalla
- **THEN** muestra las secciones "Rutas generales" y "Mis rutas", cada una con su listado o un mensaje informativo

### Requirement: Adopción de rutas generales
El botón "Agregar" DEBE abrir un modal que liste únicamente las rutas generales activas aún no adoptadas por la cooperativa. Una cooperativa NO DEBE adoptar la misma ruta general más de una vez; la interfaz bloquea las ya adoptadas y el backend rechaza duplicados.

#### Scenario: CP-86 Listar solo rutas generales activas no adoptadas
- **GIVEN** que el Administrador está en "Rutas generales" y pulsa "Agregar"
- **WHEN** se abre el modal
- **THEN** el sistema lista únicamente las rutas generales activas que la cooperativa aún no adoptó

#### Scenario: CP-87 Adoptar rutas generales
- **GIVEN** que el Administrador está en el modal de selección
- **WHEN** selecciona una o más rutas y hace clic en "Guardar"
- **THEN** el sistema las asocia en estado "Activa", muestra "Rutas agregadas exitosamente" y las refleja en "Rutas generales"

#### Scenario: Adopción duplicada rechazada por la API
- **GIVEN** una ruta general ya adoptada por la cooperativa
- **WHEN** se intenta adoptarla nuevamente por la API
- **THEN** el backend rechaza la operación con un error de conflicto

### Requirement: Rutas generales adoptadas no editables
El administrador de cooperativa NO DEBE poder editar los datos de una ruta general adoptada; solo consultar su detalle y alternar el interruptor Activa/Inactiva. No existe la acción de desvincular o eliminar.

#### Scenario: Modificación de datos de ruta general rechazada
- **GIVEN** un Administrador de cooperativa con una ruta general adoptada
- **WHEN** intenta modificar los datos de esa ruta general por la API
- **THEN** el backend responde HTTP 403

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

### Requirement: Registro de rutas específicas
El administrador SHALL poder registrar rutas específicas con los mismos campos, formatos y validaciones de las rutas generales (nombre con prefijo, distancia, tiempo, paradas secuenciales, origen distinto del destino, descripción, texto adicional con sus límites y opción marcada por defecto "Crear también la ruta de retorno"). Las rutas MUST NOT incluir precio y MUST usar el catálogo de localidades.

#### Scenario: CP-92 Registrar una ruta específica con datos válidos
- **GIVEN** que el Administrador está en "Mis rutas" y pulsa "Nueva ruta"
- **WHEN** selecciona Origen y Destino distintos, ingresa distancia mayor a 0 y tiempo estimado válido, define sus localidades, mantiene marcada "Crear también la ruta de retorno" y confirma sin que exista previamente el retorno en su cooperativa
- **THEN** el sistema registra en la misma petición la ruta específica y su ruta de retorno (Origen y Destino invertidos, misma distancia, tiempo, sufijo, descripción y paradas en orden inverso si existen), ambas "Activa" e independientes entre sí en "Mis rutas"

### Requirement: Unicidad de rutas específicas por cooperativa
No DEBEN existir dos rutas específicas de la misma cooperativa con el mismo Origen, Destino y Distancia. Otra cooperativa PUEDE registrar esa misma combinación.

#### Scenario: CP-93 Rutas similares entre cooperativas distintas
- **GIVEN** que otra cooperativa ya registró una ruta específica
- **WHEN** el Administrador registra una con el mismo Origen, Destino y Distancia en su cooperativa
- **THEN** el sistema registra la ruta exitosamente sin conflicto

#### Scenario: Duplicado dentro de la misma cooperativa
- **GIVEN** que la cooperativa ya tiene una ruta específica con cierto Origen, Destino y Distancia
- **WHEN** intenta registrar otra con la misma combinación
- **THEN** el sistema impide el registro con un mensaje de error de duplicado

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

### Requirement: Cooperativa desactivada
Si la cooperativa está desactivada, el sistema DEBE bloquear el acceso y las acciones sobre sus rutas, y DEBE conservar su información.

#### Scenario: CP-98 Bloquear la gestión de rutas
- **GIVEN** que la cooperativa del Administrador está "Desactivada"
- **WHEN** intenta acceder al submódulo "Rutas" o actuar sobre sus rutas
- **THEN** el sistema bloquea la acción, oculta las secciones de rutas y muestra "Cooperativa desactivada", conservando la información de las rutas

### Requirement: Auditoría de rutas de cooperativa
El sistema DEBE registrar en auditoría la adopción de rutas generales, la creación y edición de rutas específicas y los cambios de estado, sin datos sensibles.

#### Scenario: Registro de auditoría
- **GIVEN** que el Administrador adopta una ruta general o cambia el estado de una ruta
- **WHEN** la operación finaliza
- **THEN** el sistema guarda un registro de auditoría con usuario, acción, entidad y resultado

### Requirement: Creación automática opcional de ruta de retorno en cooperativa
Al registrar una ruta específica, el sistema SHALL respetar la opción "Crear también la ruta de retorno" (marcada por defecto) dentro del alcance exclusivo de la cooperativa del usuario. Si se desmarca, MUST crear únicamente la ruta ingresada; si el retorno ya existe en esa misma cooperativa con igual distancia, MUST omitirlo sin duplicar y mostrar "Ruta registrada. La ruta de retorno ya existía".

#### Scenario: CA-84.1 Registrar ruta específica sin ruta de retorno
- **GIVEN** que el Administrador de cooperativa está en el formulario de nueva ruta específica
- **WHEN** completa datos válidos, desmarca "Crear también la ruta de retorno" y confirma
- **THEN** el sistema registra únicamente la ruta ingresada en "Mis rutas" sin crear ruta de retorno

#### Scenario: CA-84.2 Omitir retorno específico ya existente en la cooperativa
- **GIVEN** que la cooperativa ya tiene registrada la ruta en sentido inverso con la misma distancia
- **WHEN** el Administrador de cooperativa registra la ruta principal con "Crear también la ruta de retorno" marcada
- **THEN** el sistema registra únicamente la ruta principal en "Mis rutas" sin duplicar el retorno y muestra "Ruta registrada. La ruta de retorno ya existía"

### Requirement: Suspensión temporal de rutas de la cooperativa
El administrador SHALL poder suspender y levantar la suspensión de sus rutas específicas, indicando motivo obligatorio y fecha estimada de fin opcional. Mientras la suspensión esté vigente, la ruta conserva su estado activo, no aparece en el selector para crear frecuencias ni turnos `EXTRA`, no admite nuevas programaciones ni asignaciones, y sus turnos futuros `PROGRAMADO` pasan a `PENDIENTE_REPROGRAMACION` con causa `SUSPENSION_RUTA`. Si tiene `fecha_estimada_fin`, la suspensión se considera levantada automáticamente a las `00:00` (hora Ecuador) de dicha fecha.

#### Scenario: Suspender una ruta específica
- **WHEN** el administrador suspende una ruta propia con motivo y fecha estimada de fin
- **THEN** la ruta queda marcada como suspendida, sus turnos futuros pasan a `PENDIENTE_REPROGRAMACION` y se registra la auditoría

#### Scenario: Suspender una ruta ajena
- **WHEN** un `ADMIN_COOPERATIVA` intenta suspender una ruta de otra cooperativa
- **THEN** el sistema responde HTTP 403
