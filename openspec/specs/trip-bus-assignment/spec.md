# trip-bus-assignment Specification

## Purpose

Permite al Administrador de Cooperativa asignar, reemplazar y desasignar buses de sus turnos (manual o directa en lote), validando elegibilidad, solapamiento, continuidad de ubicación y turnos par, con control de concurrencia. La asignación aleatoria queda fuera de alcance del prototipo.

## Requirements

### Requirement: Elegibilidad del bus para un turno
El sistema SHALL exigir que el bus pertenezca a la cooperativa del turno (HTTP 403 en caso contrario) y no esté `INACTIVO` (nunca se muestran buses `INACTIVO` como elegibles). La asignación de un turno `REGULAR` MUST usar un bus `EN_SERVICIO`; un turno `EXTRA` MUST usar únicamente un bus `EN_REPOSO`; los reemplazos MAY usar buses `EN_SERVICIO` o `EN_REPOSO`. La ruta del turno MUST seguir siendo elegible y no suspendida efectivamente, salvo reprogramación permitida.

#### Scenario: Buses no elegibles en turno regular
- **WHEN** el administrador intenta asignar un bus de otra cooperativa, `INACTIVO` o `EN_REPOSO` a un turno `REGULAR` `PENDIENTE_BUS`
- **THEN** el sistema excluye los buses de la lista y rechaza la asignación en el backend (HTTP 403 para otra cooperativa, HTTP 422 para los demás)

#### Scenario: Bus en reposo para un turno extra
- **WHEN** el administrador asigna un bus `EN_REPOSO` a un turno `EXTRA` que cumple solapamiento y continuidad
- **THEN** el sistema acepta la asignación, y rechaza asignar buses `EN_SERVICIO` o `INACTIVO` a turnos `EXTRA`

### Requirement: Solapamiento de horarios del bus
El sistema MUST impedir que un bus tenga dos turnos en estado efectivo `PROGRAMADO` o `EN_CURSO` cuyos intervalos `[salida, llegada estimada + margen)` se crucen, con margen igual a 0 por defecto. El borde exacto SHALL ser válido. La validación MUST aplicarse en asignación, turnos `EXTRA`, reemplazos y reprogramaciones.

#### Scenario: Solapamiento y borde exacto
- **WHEN** un bus con un turno `PROGRAMADO` de `08:00` a `10:00` recibe otro que sale a las `09:00` y luego otro que sale a las `10:00`
- **THEN** el sistema rechaza el de las `09:00` por solapamiento y acepta el de las `10:00`

### Requirement: Continuidad de ubicación del bus
El sistema SHALL comparar, por localidad, el origen del turno con la ubicación lógica del bus (destino de su último turno previo `PROGRAMADO`, `EN_CURSO` o `FINALIZADO`; sin historial se asume en el origen) y el destino del turno con el origen de su siguiente turno asignado. En modo `ADVERTENCIA` (por defecto) MUST permitir con alerta descriptiva registrada en auditoría indicando localidades, ruta y fecha/hora (`DD-MM-YYYY HH:MM`) sin corchetes (`"El turno previo del bus ({Origen} a {Destino} {fecha_hora}) sufrió una interrupción, asegúrese de que el bus se encuentre disponible antes de asignar el nuevo turno."`, `"El último turno registrado para el bus finaliza en {Destino_prev} ({Origen_prev} a {Destino_prev} {fecha_hora_prev}), pero el turno que intenta asignarle inicia en {Origen}."` y `"El destino del turno a asignar: {Destino}, no coincide con el origen del siguiente turno ya asignado al bus ({Origen_sig} a {Destino_sig} {fecha_hora_sig})."`). En `ESTRICTO` MUST rechazar; en `DESACTIVADO` no valida.

#### Scenario: Bus en otra localidad
- **WHEN** el último turno de un bus terminó en una localidad distinta al origen del turno a asignar, el modo es `ADVERTENCIA` y se asigna manualmente
- **THEN** el sistema muestra y registra la advertencia con localidades, ruta y fecha/hora (sin corchetes) y asigna el bus tras la confirmación; con `ESTRICTO` rechaza la asignación

#### Scenario: Ubicación desconocida tras interrupción
- **WHEN** el último turno del bus fue `INTERRUMPIDO` sin darlo de baja
- **THEN** su ubicación es `DESCONOCIDA`: en `ADVERTENCIA` avisa y en `ESTRICTO` bloquea hasta que complete un nuevo turno asignado manualmente

### Requirement: Asignación manual y directa en lote
El sistema SHALL permitir asignar un bus a un turno `PENDIENTE_BUS` mostrando solo buses elegibles y señalando los que generarían advertencia, y asignar un mismo bus a varios turnos seleccionados validándolos uno a uno en orden cronológico, asignando los válidos y devolviendo los fallidos con su motivo. Al asignar, el turno MUST pasar a `PROGRAMADO` y crear su inventario de asientos en una sola transacción.

#### Scenario: Asignación individual
- **WHEN** el administrador asigna un bus `EN_SERVICIO` sin conflictos a un turno `PENDIENTE_BUS`
- **THEN** el sistema asigna el bus, crea el inventario, pasa el turno a `PROGRAMADO` y audita la operación

#### Scenario: Lote con resultados parciales
- **WHEN** el administrador asigna un único bus a varios turnos, algunos con horarios solapados
- **THEN** el sistema asigna los que no se solapan, informa los demás con su motivo y audita un evento por turno bajo un mismo lote

### Requirement: Turno par de ida y retorno
El sistema SHALL permitir enlazar dos turnos de la misma cooperativa con origen y destino invertidos y salida de retorno no anterior a la llegada de ida más el margen, con un máximo de un par por turno. Asignar, reemplazar o desasignar el bus de un turno con par MUST aplicarse a ambos en la misma transacción o rechazarse por completo. Cancelar un turno MUST romper el enlace sin cancelar a su par.

#### Scenario: Reemplazo de bus en un par
- **WHEN** el administrador reemplaza el bus de un turno enlazado con su par
- **THEN** el sistema aplica el cambio a ambos en una transacción, o lo rechaza por completo si el par no puede recibirlo

#### Scenario: Cancelar un turno con par
- **WHEN** el administrador cancela solo la ida
- **THEN** el retorno no se cancela y el enlace entre ambos se elimina

### Requirement: Reemplazo y desasignación de bus
El sistema SHALL permitir reemplazar el bus de un turno `PROGRAMADO` o `PENDIENTE_REPROGRAMACION` por otro con capacidad total igual o mayor (siempre, haya o no reservas) y suficientes asientos activos para las reservas vigentes, regenerando el inventario. Desasignar (`PROGRAMADO → PENDIENTE_BUS`) MUST permitirse solo sin reservas vigentes. Un turno `EN_CURSO` MUST NOT cambiar ni perder su bus. Sin bus elegible, el sistema SHALL sugerir cancelar el turno.

#### Scenario: Reemplazo con capacidad
- **WHEN** un turno `PROGRAMADO` con un bus de 40 asientos se reemplaza existiendo buses `EN_REPOSO` de 36 y de 42 asientos
- **THEN** el sistema solo ofrece el de 42, lo asigna, regenera el inventario y registra el cambio

#### Scenario: Desasignar con reservas
- **WHEN** el administrador intenta desasignar el bus de un turno con reservas vigentes
- **THEN** el sistema rechaza la operación e indica que debe reemplazarlo

### Requirement: Concurrencia en asignaciones
Toda asignación, reemplazo o reprogramación SHALL bloquear las filas de los buses involucrados con `SELECT ... FOR UPDATE` en orden ascendente de `id` y revalidar las condiciones dentro de la transacción, coordinándose con la edición de estructura del bus y con asignaciones simultáneas, sin bloqueos mutuos ni asignaciones duplicadas.

#### Scenario: Asignaciones simultáneas
- **WHEN** dos solicitudes simultáneas intentan asignar el mismo bus a dos turnos solapados
- **THEN** solo una se confirma y la otra se rechaza por solapamiento

#### Scenario: Estructura del bus durante una asignación
- **WHEN** se edita la estructura de un bus mientras se le asigna su primer turno
- **THEN** el sistema serializa ambas operaciones y respeta el bloqueo estructural resultante

### Requirement: Auditoría de asignaciones
El sistema SHALL auditar bajo el módulo `TURNOS` toda asignación, reemplazo y desasignación con turno, bus anterior y nuevo, resultado y motivo, incluyendo las advertencias de continuidad; las asignaciones en lote MUST compartir identificador de lote y registrar un evento por turno.

#### Scenario: Asignación rechazada
- **WHEN** se rechaza una asignación por solapamiento, elegibilidad o continuidad estricta
- **THEN** el sistema registra un evento con resultado rechazado y el motivo
