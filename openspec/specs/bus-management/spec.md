# Bus Management Specification

## Purpose

Permite al Administrador de Cooperativa registrar, consultar, editar y dar de baja lógica los buses de su cooperativa, individualmente o por lote, con estados operativos, aislamiento por cooperativa y trazabilidad por auditoría.

## Requirements

### Requirement: Acceso exclusivo del Administrador de Cooperativa a Buses
El sistema SHALL permitir gestionar buses únicamente a usuarios con rol `ADMIN_COOPERATIVA`, aunque posean otros roles. Cualquier usuario sin ese rol, incluido quien solo sea `ADMIN_GENERAL`, MUST recibir HTTP 403.

#### Scenario: Usuario sin rol ADMIN_COOPERATIVA
- **WHEN** un usuario autenticado sin el rol `ADMIN_COOPERATIVA` invoca cualquier operación sobre buses
- **THEN** el sistema responde HTTP 403 sin ejecutar la operación

#### Scenario: Usuario con ADMIN_COOPERATIVA y otros roles
- **WHEN** un usuario con `ADMIN_COOPERATIVA` y `PASAJERO` consulta los buses de su cooperativa
- **THEN** el sistema autoriza la operación

### Requirement: Aislamiento por cooperativa
El sistema SHALL validar en backend la pertenencia del bus a la cooperativa del usuario autenticado y MUST ignorar identificadores de cooperativa enviados por el cliente. El acceso a un bus de otra cooperativa MUST responder HTTP 403.

#### Scenario: Bus de otra cooperativa
- **WHEN** un `ADMIN_COOPERATIVA` intenta consultar, editar o cambiar el estado de un bus de otra cooperativa
- **THEN** el sistema responde HTTP 403 y registra el intento rechazado en auditoría

### Requirement: Cooperativa desactivada
Si la cooperativa del usuario está desactivada, la interfaz SHALL ocultar la gestión de buses y mostrar únicamente el mensaje «Cooperativa desactivada». El backend SHALL permitir la consulta propia en solo lectura y MUST rechazar toda escritura con HTTP 403.

#### Scenario: Acceso con cooperativa desactivada
- **WHEN** el administrador de una cooperativa desactivada abre el módulo "Buses"
- **THEN** el sistema muestra únicamente «Cooperativa desactivada» sin controles de gestión

#### Scenario: Escritura con cooperativa desactivada
- **WHEN** ese administrador intenta crear, editar o cambiar el estado de un bus por la API
- **THEN** el sistema responde HTTP 403 y conserva los datos sin cambios

### Requirement: Validación de los datos del bus
El sistema SHALL exigir número de bus entero entre 1 y 999, único por cooperativa incluso entre buses inactivos; placa con formato `^[A-Z]{3}-\d{3,4}$`, recortada, en mayúsculas y única globalmente; tipo `ESTANDAR` o `DOBLE_PISO`; marca opcional de hasta 50 caracteres; y año opcional entre 2000 y el año actual.

#### Scenario: Placa con formato inválido
- **WHEN** el administrador guarda un bus con una placa que no cumple el formato
- **THEN** el sistema impide guardar e indica el motivo en el campo placa

#### Scenario: Placa duplicada entre cooperativas
- **WHEN** el administrador usa una placa ya registrada en cualquier cooperativa y en cualquier estado
- **THEN** el sistema impide guardar y muestra que la placa ya está registrada

#### Scenario: Número de bus repetido solo en otra cooperativa
- **WHEN** el administrador usa un número que existe únicamente en otra cooperativa
- **THEN** el sistema permite el registro

#### Scenario: Número de bus repetido en la propia cooperativa
- **WHEN** el administrador usa un número ya existente en su cooperativa, incluso de un bus inactivo
- **THEN** el sistema impide guardar y muestra que el número ya existe en su cooperativa

#### Scenario: Valores fuera de rango
- **WHEN** el administrador ingresa un número fuera de 1–999 o un año fuera del rango permitido
- **THEN** el sistema impide guardar e identifica cada campo con su motivo

### Requirement: Capacidad por tipo de bus y distribución por piso
El sistema SHALL exigir una cantidad de asientos entre 40 y 45 para `ESTANDAR` y entre 43 y 64 para `DOBLE_PISO`. Para `DOBLE_PISO` MUST indicarse la cantidad del primer piso entre 12 y 16 asientos; la diferencia (`capacidad - primer_piso`) corresponde automáticamente al segundo piso.

#### Scenario: Capacidad fuera del rango del tipo
- **WHEN** el administrador ingresa una capacidad fuera de 40–45 para `ESTANDAR` o fuera de 43–64 para `DOBLE_PISO`
- **THEN** el sistema impide guardar e indica el rango permitido para el tipo de bus

#### Scenario: Distribución de dos pisos inválida
- **WHEN** el administrador registra o edita un bus de dos pisos con una cantidad del primer piso menor a 12 o mayor a 16
- **THEN** el sistema impide guardar e indica que el primer piso debe tener entre 12 y 16 asientos

#### Scenario: Distribución válida de dos pisos
- **WHEN** el administrador registra o edita un bus `DOBLE_PISO` con capacidad entre 43 y 64 y primer piso entre 12 y 16
- **THEN** el sistema asigna los asientos `1..primer_piso` al piso 1 y los restantes (`capacidad - primer_piso`) al piso 2

### Requirement: Registro de bus individual
El sistema SHALL registrar un bus con sus asientos `1..N` generados en estado activo dentro de una única transacción. El bus MUST nacer en estado `EN_SERVICIO`.

#### Scenario: Registro exitoso
- **WHEN** el administrador confirma un bus con datos válidos
- **THEN** el sistema lo guarda en `EN_SERVICIO`, genera sus asientos activos, muestra "Bus registrado exitosamente", lo añade al listado y registra la auditoría

### Requirement: Registro de buses por lote
El sistema SHALL permitir registrar entre 1 y 30 buses en una operación mediante una tabla rápida generada con número inicial ascendente y datos base replicados. Todas las columnas, incluida la placa y el primer piso, MUST ser editables por fila. El último número de la secuencia MUST NOT superar 999.

#### Scenario: Lote válido
- **WHEN** el administrador completa todas las filas con datos válidos, sin duplicados, y confirma
- **THEN** el sistema registra todos los buses en `EN_SERVICIO` con sus asientos activos en una sola transacción y muestra confirmación

#### Scenario: Fila inválida en el lote
- **WHEN** al menos una fila tiene un dato inválido, un número o placa repetidos en el lote o ya existentes
- **THEN** el sistema no guarda ningún bus ni asiento y resalta las filas con error y su motivo

#### Scenario: Lote excede los límites
- **WHEN** el administrador solicita más de 30 buses o una secuencia cuyo último número supera 999
- **THEN** el sistema impide persistir el lote e indica el límite excedido

### Requirement: Estados del bus
El sistema SHALL manejar un único estado por bus con los valores `EN_SERVICIO`, `EN_REPOSO` e `INACTIVO`. El administrador SHALL poder alternar un bus activo entre `EN_SERVICIO` y `EN_REPOSO`, lo que únicamente lo excluye de nuevas programaciones regulares sin afectar turnos ya asignados.

#### Scenario: Alternar entre servicio y reposo
- **WHEN** el administrador cambia un bus activo al otro estado operativo y confirma
- **THEN** el sistema actualiza el estado, lo refleja en el listado y registra la auditoría

#### Scenario: Estado destino inválido
- **WHEN** se envía un cambio a un estado distinto de los tres permitidos
- **THEN** el sistema rechaza la operación

### Requirement: Baja lógica y reactivación
La desactivación de un bus SHALL ser una baja lógica previa confirmación, sin eliminación física. Al reactivar un bus `INACTIVO`, el administrador MUST elegir obligatoriamente el nuevo estado `EN_SERVICIO` o `EN_REPOSO`.

#### Scenario: Desactivar un bus sin turnos ni reservas
- **WHEN** el administrador confirma desactivar un bus que no tiene turnos ni reservas asociados
- **THEN** el sistema lo pasa a `INACTIVO`, conserva su información y asientos, muestra "Bus desactivado exitosamente" y registra la auditoría

#### Scenario: Reactivar eligiendo estado
- **WHEN** el administrador activa un bus inactivo y elige `EN_SERVICIO` o `EN_REPOSO` en el modal
- **THEN** el sistema deja el bus exactamente en el estado elegido y registra la reactivación

#### Scenario: Reactivar sin elegir estado
- **WHEN** se solicita reactivar un bus sin estado destino operativo
- **THEN** el sistema rechaza la operación

### Requirement: Edición de buses
El sistema SHALL permitir editar un bus en cualquier estado, incluido `INACTIVO`, sin alterar su estado, y MUST aplicar nuevamente todas las validaciones y reglas de unicidad. La estructura (tipo, capacidad y distribución por piso) SHALL editarse únicamente desde «Editar bus».

#### Scenario: Editar un bus inactivo
- **WHEN** el administrador modifica campos válidos de un bus `INACTIVO` y confirma
- **THEN** el sistema actualiza los datos, mantiene el bus `INACTIVO`, muestra "Bus actualizado exitosamente" y registra la auditoría

### Requirement: Bloqueo estructural por historial de turnos o reservas
Si el bus ha tenido cualquier turno o reserva asociada, incluso finalizada o cancelada, el sistema SHALL bloquear en interfaz y backend el tipo, la capacidad y la distribución por piso, permitiendo editar solo número, placa, marca y año.

#### Scenario: Estructura bloqueada
- **WHEN** el administrador intenta modificar la estructura de un bus con historial de turnos o reservas
- **THEN** la interfaz muestra esos campos en solo lectura y el backend rechaza el cambio

#### Scenario: Estructura editable sin historial
- **WHEN** el bus nunca ha tenido turnos ni reservas
- **THEN** el administrador puede modificar tipo, capacidad y distribución por piso

### Requirement: Enlace con turnos y reservas mediante guard
El backend SHALL consultar `TripReservationGuard` antes de cambiar la estructura de un bus (historial) y antes de desactivarlo (turnos en curso y futuros). Con el módulo de Turnos disponible, el guard MUST informar el historial, el turno en curso y los turnos futuros reales del bus usando el estado efectivo; la parte de Reservas MUST seguir informando ausencia de asociaciones y no bloquear hasta que exista ese módulo.

#### Scenario: Guard por defecto
- **WHEN** se desactiva o reestructura un bus que nunca ha tenido turnos ni reservas
- **THEN** el guard no reporta asociaciones y la operación continúa

#### Scenario: Guard con turno en curso
- **WHEN** el guard reporta un turno en curso del bus al intentar desactivarlo
- **THEN** el sistema impide la baja normal y ofrece la baja de emergencia

#### Scenario: Guard con turnos futuros
- **WHEN** el guard reporta turnos futuros afectados al desactivar el bus
- **THEN** el modal informa el número de turnos y reservas afectados y, al confirmar, el bus pasa a `INACTIVO`, los turnos pasan a `PENDIENTE_REPROGRAMACION` y se abre «Turnos afectados»

#### Scenario: Estructura bloqueada por turno histórico
- **WHEN** el bus tiene cualquier turno en cualquier estado, incluso cancelado o finalizado, y se intenta cambiar su estructura
- **THEN** el guard reporta historial y el backend rechaza el cambio

### Requirement: Baja de emergencia de un bus con turno en curso
El sistema SHALL ofrecer en «Buses» la baja de emergencia cuando el bus tenga un turno en curso, con motivo obligatorio y confirmación explícita escribiendo `CONFIRMAR`, aplicando los efectos definidos para las contingencias de turnos en una única transacción y auditando la acción bajo `TURNOS`.

#### Scenario: Ofrecer la baja de emergencia
- **WHEN** el administrador intenta desactivar un bus con un turno en curso
- **THEN** la interfaz muestra la opción de baja de emergencia con campo de motivo y confirmación `CONFIRMAR`

### Requirement: Listado, búsqueda y filtros de buses
El sistema SHALL listar solo los buses de la cooperativa del usuario con número, placa, tipo, asientos activos sobre total, marca, año y estado. SHALL permitir buscar por número o placa y filtrar por estado y por tipo, mostrando un mensaje informativo sin coincidencias.

#### Scenario: Filtrar y buscar
- **WHEN** el administrador busca por número o placa o aplica filtros de estado o tipo
- **THEN** el sistema muestra solo los buses propios que cumplen los criterios

#### Scenario: Sin coincidencias
- **WHEN** ningún bus cumple los criterios
- **THEN** el sistema muestra un mensaje informativo

### Requirement: Auditoría de buses
El sistema SHALL auditar bajo el módulo `BUSES` toda creación individual o por lote, edición y cambio de estado, incluidos intentos rechazados y fallidos, con usuario, rol, cooperativa, fecha y hora, acción, entidad, resultado, motivo y valores anterior y nuevo, sin datos sensibles. Los éxitos de un lote MUST compartir identificador; un lote revertido MUST registrar un evento de fallo o rechazo sin eventos de éxito.

#### Scenario: Lote revertido
- **WHEN** un lote falla y su transacción se revierte
- **THEN** no queda ningún registro de éxito y se registra un evento de fallo o rechazo del lote
