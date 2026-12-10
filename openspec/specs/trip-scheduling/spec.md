# trip-scheduling Specification

## Purpose

Permite al Administrador de Cooperativa generar turnos de forma masiva desde frecuencias, registrar turnos manuales `EXTRA`, editar o reprogramar turnos y consultarlos, garantizando unicidad, idempotencia y llegada estimada correcta.

## Requirements

### Requirement: Acceso y pertenencia en turnos
El sistema SHALL aplicar a los turnos las mismas reglas de rol, pertenencia y cooperativa desactivada que las frecuencias: solo `ADMIN_COOPERATIVA` de su cooperativa, HTTP 403 ante recursos ajenos o escrituras con la cooperativa desactivada, conservando la lectura propia.

#### Scenario: Turno de otra cooperativa
- **WHEN** un `ADMIN_COOPERATIVA` intenta consultar o modificar un turno de otra cooperativa
- **THEN** el sistema responde HTTP 403 y registra el intento rechazado

### Requirement: Rango y parámetros de generación masiva
El sistema SHALL permitir generar turnos desde una, varias o todas las frecuencias `ACTIVAS` con una fecha de inicio no anterior a hoy (por defecto hoy) y una cantidad de días entre 1 y 30 (por defecto 15). La corrida MUST NOT superar 2.000 turnos.

#### Scenario: Rango inválido
- **WHEN** el administrador solicita menos de 1 o más de 30 días, o una fecha de inicio anterior a hoy
- **THEN** el sistema impide la generación e indica el rango permitido

#### Scenario: Tope por corrida
- **WHEN** la combinación de frecuencias y días superaría los 2.000 turnos
- **THEN** el sistema impide la generación e indica que debe reducir el rango o las frecuencias

### Requirement: Generación de turnos regulares desde frecuencias
Para cada frecuencia seleccionada, el sistema SHALL generar un turno `REGULAR` en estado `PENDIENTE_BUS` por cada salida dentro de la intersección entre el rango pedido y la vigencia de la frecuencia, filtrada por sus días de la semana, heredando categoría y recargo. Para el día actual MUST omitir las salidas pasadas o dentro del cierre de venta en línea.

#### Scenario: Generar dentro de la vigencia
- **WHEN** una frecuencia vence en 3 días y el administrador genera 30 días
- **THEN** el sistema crea turnos únicamente para los 3 días vigentes

#### Scenario: Salidas del día actual
- **WHEN** se genera hoy a las 10:00 una frecuencia con salidas a las 09:00, 10:15 y 11:00
- **THEN** omite la de las 09:00 como `HORA_PASADA`, la de las 10:15 como `EN_CIERRE_DE_VENTA` y crea la de las 11:00

### Requirement: Unicidad e idempotencia de turnos regulares
El sistema MUST impedir dos turnos `REGULAR` no cancelados con la misma cooperativa, ruta, hora de salida y categoría, y MUST NOT regenerar un slot ya creado (en cualquier estado, incluido cancelado o reprogramado) identificado por cooperativa, ruta, hora programada original y categoría. La restricción no SHALL aplicar a `EXTRA`.

#### Scenario: Generación repetida
- **WHEN** el administrador ejecuta la generación dos veces con el mismo rango
- **THEN** la segunda ejecución no crea turnos y omite los existentes como `YA_EXISTE`

#### Scenario: Borde compartido con turno cancelado
- **WHEN** el turno de las 09:00 generado por una frecuencia `05:00–09:00` fue cancelado y se genera con otra frecuencia `09:00–17:00`
- **THEN** el sistema no vuelve a crear el turno de las 09:00

#### Scenario: Misma hora con distinta categoría
- **WHEN** existen frecuencias `NORMAL` y `VIP` a las 20:00 en la misma ruta
- **THEN** el sistema genera ambos turnos sin conflicto

#### Scenario: Reprogramar hacia un horario liberado
- **WHEN** el administrador reprograma un turno `REGULAR` hacia la hora de otro turno `REGULAR` cancelado
- **THEN** el sistema lo permite porque el cancelado no ocupa el horario

### Requirement: Resultado parcial y resumen de la generación
La generación SHALL procesar cada frecuencia de forma independiente sin rechazar la corrida completa por fallos parciales, y MUST devolver un resumen con turnos creados, omitidos (`YA_EXISTE`, `HORA_PASADA`, `EN_CIERRE_DE_VENTA`) y rechazados (`RUTA_INACTIVA`, `RUTA_SUSPENDIDA`, `RUTA_SIN_PRECIO`, `RUTA_NO_ADOPTADA`, `SIN_TIEMPO_ESTIMADO`, `TARIFA_RECARGO_INVALIDA`, `ERROR_INESPERADO`), con detalle por frecuencia y fecha.

#### Scenario: Una ruta dejó de ser elegible
- **WHEN** una de las frecuencias seleccionadas pertenece a una ruta inactiva o sin precio
- **THEN** el sistema genera los turnos de las demás frecuencias y reporta la afectada como rechazada con su motivo

#### Scenario: Error inesperado en una frecuencia
- **WHEN** ocurre un error inesperado procesando una frecuencia
- **THEN** se revierte solo ese bloque, se reporta `ERROR_INESPERADO` y continúa con el resto

### Requirement: Llegada estimada con fecha completa
El sistema SHALL calcular `fecha_hora_llegada_estimada` como la salida más el tiempo estimado de la ruta, como fecha y hora completas en UTC, conservando la fecha correcta en viajes que cruzan la medianoche. Es una copia tomada al crear o reprogramar el turno.

#### Scenario: Viaje que cruza la medianoche
- **WHEN** se crea un turno que sale a las 22:00 (Ecuador) en una ruta de 6 horas
- **THEN** su llegada estimada es las 04:00 del día siguiente en hora de Ecuador

#### Scenario: Cambio posterior del tiempo de la ruta
- **WHEN** se modifica el tiempo estimado de una ruta
- **THEN** los turnos ya creados conservan su llegada estimada

### Requirement: Turnos manuales EXTRA
El sistema SHALL permitir crear un turno `EXTRA` sobre una ruta elegible (no suspendida efectivamente) con salida no anterior al momento actual, categoría (`NORMAL` sin recargo o `VIP` con recargo obligatorio) y motivo obligatorio de 5 a 200 caracteres, sin frecuencia asociada. Si se asigna bus al crearlo, MUST ser un bus `EN_REPOSO`.

#### Scenario: Registrar turno extra
- **WHEN** el administrador ingresa ruta elegible, fecha y hora futuras, categoría válida, motivo y opcionalmente un bus `EN_REPOSO`, y confirma
- **THEN** el sistema crea un turno `EXTRA` sin frecuencia con la llegada calculada y registra la auditoría

#### Scenario: Motivo faltante
- **WHEN** el administrador omite el motivo o usa menos de 5 o más de 200 caracteres
- **THEN** el sistema impide la creación e indica el motivo del error

### Requirement: Edición y reprogramación de turnos
El sistema SHALL permitir editar fecha y hora de salida, categoría, recargo y motivo únicamente mientras el estado efectivo sea `PENDIENTE_BUS` o `PROGRAMADO`; la ruta y la cooperativa MUST NOT ser editables. Cambiar fecha u hora MUST recalcular la llegada y revalidar solapamiento, continuidad y unicidad; con reservas vigentes MUST exigir motivo y notificar. Cambiar categoría o recargo con reservas MUST rechazarse.

#### Scenario: Reprogramar con reservas
- **WHEN** el administrador cambia la hora de un turno `PROGRAMADO` con reservas vigentes sin motivo y luego con motivo
- **THEN** el sistema rechaza el primer intento; con motivo recalcula la llegada, notifica a los pasajeros afectados y audita el cambio

#### Scenario: Editar un turno en curso
- **WHEN** el administrador intenta editar un turno cuyo estado efectivo es `EN_CURSO` aunque esté guardado como `PROGRAMADO`
- **THEN** el sistema rechaza la edición

### Requirement: Listado y filtros de turnos
El sistema SHALL listar los turnos de la cooperativa con ruta, salida y llegada, bus, tipo, categoría, recargo, estado efectivo, estado de venta y asientos disponibles sobre el total, filtrables por rango de fechas (por defecto de hoy hasta mañana en horario Ecuador), ruta, bus, estado, tipo, categoría y frecuencia, con mensaje informativo sin coincidencias.

#### Scenario: Filtrar turnos
- **WHEN** el administrador aplica filtros de fecha, ruta, bus, estado, tipo, categoría o frecuencia
- **THEN** el sistema muestra solo los turnos propios que cumplen los criterios usando el estado efectivo

### Requirement: Auditoría de generación y turnos
El sistema SHALL auditar bajo el módulo `TURNOS` cada generación (con identificador de lote compartido y su resumen), creación manual y edición, incluidos intentos rechazados o fallidos, con valores anterior y nuevo y sin datos sensibles.

#### Scenario: Auditoría de un lote
- **WHEN** finaliza una generación masiva
- **THEN** se registran los eventos con un identificador de lote común y el resumen de resultados
