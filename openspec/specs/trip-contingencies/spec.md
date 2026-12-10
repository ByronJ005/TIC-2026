# trip-contingencies Specification

## Purpose

Gestiona el impacto sobre los turnos cuando un bus se da de baja o una ruta se desactiva indefinidamente o suspende temporalmente, incluyendo la baja de emergencia, la vista «Turnos afectados» y el guard real de Turnos.

## Requirements

### Requirement: Baja normal de un bus con turnos
Si el bus tiene un turno en estado efectivo `EN_CURSO`, el sistema MUST impedir la baja normal y ofrecer la baja de emergencia. Si solo tiene turnos futuros `PROGRAMADO`, el modal SHALL informar los turnos y reservas afectados y, al confirmar, el bus pasa a `INACTIVO`, esos turnos pasan a `PENDIENTE_REPROGRAMACION` con causa `BAJA_BUS`, conservan sus reservas, dejan de admitir ventas y se redirige a «Turnos afectados».

#### Scenario: Baja con turnos futuros
- **WHEN** el administrador desactiva un bus con turnos futuros `PROGRAMADO` y confirma el modal
- **THEN** el bus queda `INACTIVO`, los turnos pasan a `PENDIENTE_REPROGRAMACION` con causa `BAJA_BUS` y se abre «Turnos afectados»

#### Scenario: Baja con turno en curso
- **WHEN** el administrador intenta la baja normal de un bus con un turno `EN_CURSO`
- **THEN** el sistema impide la baja, mantiene bus y turno sin cambios y ofrece la baja de emergencia

### Requirement: Baja de emergencia de un bus
Con un turno `EN_CURSO`, el `ADMIN_COOPERATIVA` SHALL poder ejecutar la baja de emergencia con motivo obligatorio de 10 a 200 caracteres y confirmación escribiendo `CONFIRMAR`. En una única transacción el bus pasa a `INACTIVO`, el turno en curso a `INTERRUMPIDO` y los turnos futuros `PROGRAMADO` a `PENDIENTE_REPROGRAMACION` (`BAJA_BUS`) para su atención desde «Turnos afectados», registrando la acción `BAJA_EMERGENCIA`.

#### Scenario: Avería en ruta
- **WHEN** el administrador ejecuta la baja de emergencia con motivo y escribe `CONFIRMAR`
- **THEN** el bus queda `INACTIVO`, el turno en curso `INTERRUMPIDO`, los futuros `PENDIENTE_REPROGRAMACION` y se audita `BAJA_EMERGENCIA`

#### Scenario: Confirmación o motivo inválido
- **WHEN** el administrador no escribe `CONFIRMAR` o el motivo tiene menos de 10 o más de 200 caracteres
- **THEN** el sistema rechaza la operación sin modificar ningún estado

### Requirement: Turno interrumpido
Un turno `INTERRUMPIDO` SHALL poder originarse por la baja de emergencia, por desactivación o suspensión de ruta con turno en curso, o manualmente mediante «Registrar interrupción» con motivo obligatorio sobre un turno `EN_CURSO`. Nunca MUST pasar a `FINALIZADO` ni `CANCELADO`.

#### Scenario: Interrupción manual
- **WHEN** el administrador registra una interrupción con motivo sobre un turno `EN_CURSO` sin dar de baja el bus
- **THEN** el turno pasa a `INTERRUMPIDO` y la ubicación del bus queda `DESCONOCIDA`

### Requirement: Desactivación indefinida (hasta nuevas disposiciones) de una ruta
Al desactivar indefinidamente una ruta, el sistema SHALL pasar sus turnos futuros (`PENDIENTE_BUS`, `PROGRAMADO`, `PENDIENTE_REPROGRAMACION`) a `CANCELADO` con motivo `RUTA_DESACTIVADA` y sus frecuencias activas a `INACTIVA`, informando en la confirmación el número de turnos y reservas afectados y gestionando las reservas vía el guard. Con un turno `EN_CURSO`, la desactivación normal MUST impedirse y solo proceder por la vía de emergencia, donde ese turno pasa a `INTERRUMPIDO`.

#### Scenario: Desactivar ruta con turnos
- **WHEN** se confirma la desactivación de una ruta con turnos futuros y frecuencias activas
- **THEN** los turnos futuros pasan a `CANCELADO` con motivo `RUTA_DESACTIVADA`, las frecuencias a `INACTIVA` y se registra la operación

#### Scenario: Ruta con turno en curso
- **WHEN** se intenta la desactivación normal de una ruta con un turno `EN_CURSO`
- **THEN** el sistema la impide y ofrece solo la vía de emergencia con motivo y confirmación explícita

### Requirement: Suspensión temporal de una ruta
El sistema SHALL ofrecer las acciones «Suspender ruta», con motivo obligatorio y fecha estimada de fin opcional, y «Levantar suspensión». Mientras la suspensión esté vigente, la ruta MUST NOT mostrarse en el selector para crear nuevas frecuencias ni turnos `EXTRA`, MUST bloquear nuevas frecuencias, generaciones, turnos `EXTRA` y asignaciones, y sus turnos futuros `PROGRAMADO` pasan a `PENDIENTE_REPROGRAMACION` con causa `SUSPENSION_RUTA`. Si se definió `fecha_estimada_fin`, al llegar las `00:00` (hora Ecuador) de dicha fecha el sistema SHALL considerar la suspensión terminada automáticamente, volviendo a habilitar la ruta sin requerir acción manual; sin fecha estimada, permanece suspendida hasta levantarla manualmente.

#### Scenario: Suspender una ruta
- **WHEN** el administrador suspende una ruta con turnos futuros `PROGRAMADO` indicando motivo y fecha estimada de fin
- **THEN** esos turnos pasan a `PENDIENTE_REPROGRAMACION` con causa `SUSPENSION_RUTA`, la ruta se oculta del listado para nuevas frecuencias o turnos `EXTRA` y se habilita automáticamente a las `00:00` (hora Ecuador) de `fecha_estimada_fin`

### Requirement: Reprogramación de turnos de una ruta suspendida
Con la ruta suspendida y `fecha_estimada_fin` definida, el sistema SHALL permitir reprogramar los turnos afectados a partir de `fecha_estimada_fin` inclusive (`>= fecha_estimada_fin`); sin fecha estimada de fin, MUST exigir levantar la suspensión primero o cancelar el turno. Al asignar un nuevo horario a un turno afectado por `SUSPENSION_RUTA`, la notificación al pasajero SHALL informar el nuevo horario e indicar que, si no está de acuerdo, puede cancelar su reserva del turno reprogramado y reservar en otras rutas alternas disponibles.

#### Scenario: Reprogramar a partir de la fecha estimada de fin
- **WHEN** el administrador reprograma un turno afectado a una fecha igual o posterior a `fecha_estimada_fin` con la ruta aún suspendida
- **THEN** el sistema permite la reprogramación y notifica a los pasajeros el nuevo horario junto con la opción de cancelar y reservar en rutas alternas

#### Scenario: Levantar la suspensión
- **WHEN** el administrador levanta la suspensión
- **THEN** la ruta vuelve a operar y los turnos afectados siguen en `PENDIENTE_REPROGRAMACION` hasta que el administrador decida

### Requirement: Cascada de rutas generales hacia cooperativas
Cuando el `ADMIN_GENERAL` desactiva o suspende una ruta general, o una cooperativa deja de adoptarla, el sistema SHALL aplicar los efectos sobre los turnos y frecuencias de todas las cooperativas adoptantes (o solo la que dejó de adoptar). La auditoría MUST registrar al actor ejecutor con un evento por cooperativa afectada y el sistema SHALL notificar a sus `ADMIN_COOPERATIVA` activos, in-app y por correo, la cantidad de frecuencias y turnos impactados.

#### Scenario: Suspensión de una ruta general adoptada por dos cooperativas
- **WHEN** el `ADMIN_GENERAL` suspende una ruta general adoptada por dos cooperativas
- **THEN** se afectan los turnos de ambas, se audita un evento por cooperativa con su `cooperativa_id` y se notifica a los administradores activos de cada una

### Requirement: Vista «Turnos afectados»
La vista `/dashboard/turnos/afectados` SHALL listar los turnos `PENDIENTE_REPROGRAMACION` de la cooperativa con ruta, fecha y hora, bus original, causa y reservas afectadas, filtrables por causa, ruta y fecha. Cada turno MUST poder resolverse mediante reemplazo de bus, cambio de fecha y hora (con bus elegible si la causa es `BAJA_BUS`), reanudación sin cambios (solo `SUSPENSION_RUTA` con suspensión levantada, bus elegible y salida futura) o cancelación con motivo.

#### Scenario: Resolver cambiando bus o fecha
- **WHEN** el administrador reemplaza el bus, o cambia la fecha y hora y elige un bus elegible, de un turno afectado
- **THEN** el sistema revalida capacidad, solapamiento, continuidad y unicidad, devuelve el turno a `PROGRAMADO`, limpia la causa, notifica vía guard y audita la resolución

#### Scenario: Reanudar sin cambios
- **WHEN** el administrador elige «Reanudar sin cambios» en un turno por `SUSPENSION_RUTA` con la suspensión levantada y salida futura
- **THEN** el turno vuelve a `PROGRAMADO` con su mismo bus y horario

#### Scenario: Reanudación no permitida
- **WHEN** intenta reanudar un turno por `BAJA_BUS`, o por `SUSPENSION_RUTA` con la suspensión activa o con salida pasada
- **THEN** el sistema rechaza la operación

### Requirement: Resolución en lote de turnos afectados
El sistema SHALL permitir cancelar o desplazar `N` días, con el mismo horario, los turnos afectados seleccionados, validando cada uno por separado, resolviendo los posibles e informando los restantes con su motivo, con un identificador de lote compartido en auditoría.

#### Scenario: Desplazar un lote
- **WHEN** el administrador desplaza 2 días varios turnos afectados con el mismo horario
- **THEN** el sistema reprograma los que superan las validaciones, informa los demás con su motivo y registra un evento por turno bajo un mismo lote

### Requirement: Guard real de turnos
El sistema SHALL sustituir la implementación por defecto de `TripReservationGuard` por una real para Turnos que: indique historial de turnos de un bus (cualquier estado), informe el impacto de desactivación del bus (turno en curso por estado efectivo y turnos futuros), informe turnos futuros activos de una ruta y exponga `route_has_trip_or_frequency_history` para cualquier turno o frecuencia. Los métodos de reservas MUST seguir devolviendo vacío o `False` hasta el módulo de Reservas.

#### Scenario: Ruta solo con turnos históricos
- **WHEN** una ruta solo tiene turnos `FINALIZADO` o `CANCELADO`, o solo una frecuencia `INACTIVA`
- **THEN** el guard reporta historial y el Origen y Destino de la ruta permanecen bloqueados

#### Scenario: Parte de Reservas
- **WHEN** se consultan reservas o pasajeros afectados
- **THEN** el guard devuelve resultados vacíos sin bloquear la operación

### Requirement: Auditoría de contingencias
El sistema SHALL auditar bajo el módulo `TURNOS` las acciones `BAJA_EMERGENCIA`, `INTERRUMPIR`, `SUSPENDER_RUTA`, `LEVANTAR_SUSPENSION`, cada resolución de turno afectado (individual o en lote) y los cambios del actor `SISTEMA`, con usuario, rol, cooperativa, fecha y hora, resultado, motivo y valores anterior y nuevo.

#### Scenario: Registro de contingencia
- **WHEN** se ejecuta una baja de emergencia o se resuelve un turno afectado
- **THEN** el sistema registra el evento con resultado, motivo y estados anterior y nuevo
