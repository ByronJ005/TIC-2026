# Design

## Context

Ver [proposal.md](proposal.md) para la motivación y [submodule08.md](../../requirements/cooperatives/submodule08.md) para las reglas. Estado actual relevante:

- El backend sigue `Router → Service → Repository` (`backend/src/api/v1`, `services`, `repositories`, `models`, `schemas`, `core`). Los permisos viven en `core/permissions.py` (`require_role`, `require_active_cooperativa`, `require_cooperativa_member`). La auditoría usa `AuditService.record` y `record_after_rollback` con `AuditContext` (resultados existentes: `SUCCESS`, `REJECTED`, `ERROR`). Las notificaciones usan `NotificationService.notify_users` (resiliente a fallos de correo).
- `services/trip_guard.py` define el protocolo `TripReservationGuard` y `NoopTripReservationGuard`; `get_trip_guard()` se invoca sin argumentos desde `BusService`, `RouteService`, `CooperativaRouteService`, `RoutePricingService` y `CooperativaFareService`.
- Los modelos `Route` (con `estimated_time_minutes`, `current_price`, `is_active`), `CooperativaGeneralRoute`, `CooperativaFare` (`RECARGO`/`DESCUENTO`), `Bus` y `BusSeat` ya existen. `Locality` es un catálogo plano `(id, name)`.
- `requirements.txt` no incluye planificador de tareas ni `tzdata`; las pruebas corren sobre SQLite y producción sobre PostgreSQL (los índices parciales usan `postgresql_where` y `sqlite_where`).
- El frontend usa Vue 3 + Pinia con `views/`, `components/<dominio>/`, `composables/`, `services/*.service.ts` y `stores/`; `turnos` hoy usa `ModulePlaceholderView` en el router.

## Goals / Non-Goals

**Goals:**
- Un único cálculo de **estado efectivo** reutilizado por reglas, validaciones y consultas.
- Integridad respaldada en base de datos (índices únicos parciales, checks y, en PostgreSQL, exclusión de solapamiento) además de las validaciones de servicio.
- Operaciones masivas (generación, asignación, cancelación, resolución) con resultado parcial y auditoría por lote.
- Sustituir el guard por una implementación real de Turnos sin romper a los servicios que ya lo consumen.

**Non-Goals:**
- Reservas, expiración de reservas, congelación de montos y notificación real de pasajeros (el guard sigue devolviendo vacío en esa parte).
- Interfaz de configuración de parámetros, calendario de feriados, salida real en andén, agrupación de localidades por terminal, personal y documentación de buses.
- Dependencias nuevas de backend o de UI.

## Decisions

### 1. Modelo de datos

Tres tablas nuevas y columnas de suspensión en `routes` (nombres en inglés, como `Bus`/`Route`; valores de enumeraciones en español como el dominio):

- `frequencies`: `cooperativa_id`, `route_id`, `mode` (`HORA_FIJA`/`INTERVALO`), `departure_time`, `start_time`, `end_time`, `interval_minutes`, `weekdays` (máscara de 7 bits o `ARRAY` equivalente portable), `valid_from`, `valid_until`, `service_category`, `surcharge_fare_id` (FK a `cooperativa_fares`, `ON DELETE SET NULL`), `is_active`. Check: `INTERVALO` exige `start_time/end_time/interval_minutes` con `interval_minutes % 5 = 0 AND BETWEEN 10 AND 120`.
- `trips`: `cooperativa_id`, `route_id`, `frequency_id` (nulo), `origin_trip_id` (reservado/en desuso tras simplificar a `REGULAR`/`EXTRA`), `paired_trip_id` (simétrico, único), `bus_id` (nulo en `PENDIENTE_BUS`), `departure_at`, `scheduled_at` (inmutable), `estimated_arrival_at`, `trip_type` (`REGULAR`/`EXTRA`), `status`, `service_category` (`NORMAL` sin recargo / `VIP` con `surcharge_fare_id` obligatorio), `surcharge_fare_id`, `reason`, `affected_cause` (`BAJA_BUS`/`SUSPENSION_RUTA`), `cancel_reason`, `generation_batch_id`. Checks de enumeraciones y `estimated_arrival_at > departure_at`.
- `trip_seats`: `trip_id`, `seat_number`, `floor`, `status` (`DISPONIBLE`/`RESERVADO`/`VENDIDO`/`BLOQUEADO`), `block_reason`, `block_origin` (`MANUAL`/`ASIENTO_INACTIVO_BUS`), `blocked_by_user_id`, `blocked_at`; única `(trip_id, seat_number)`.
- `routes`: `is_suspended`, `suspended_reason`, `suspension_estimated_end`, `suspended_at`, `suspended_by_user_id`. Se usa la misma columna para rutas generales (afecta a todos los adoptantes) y específicas.

Índices únicos parciales (PostgreSQL y SQLite):
- Operativo: `(cooperativa_id, route_id, departure_at, service_category) WHERE trip_type='REGULAR' AND status<>'CANCELADO'`.
- Idempotencia del generador: `(cooperativa_id, route_id, scheduled_at, service_category) WHERE trip_type='REGULAR'`.

*Alternativa descartada*: idempotencia por `(frequency_id, scheduled_at)`; no cubre el borde compartido entre dos frecuencias (hallazgo de revisión).

### 2. Estado efectivo como función única

`core/trips.py` expone `compute_effective_status(trip, now)` (puro, testeable) y una expresión SQL equivalente `effective_status_expr(now)` para filtros y listados, de modo que reglas y consultas no puedan divergir. Reglas: `PROGRAMADO|EN_CURSO` + reloj → `EN_CURSO`/`FINALIZADO`; `PENDIENTE_BUS|PENDIENTE_REPROGRAMACION` con salida pasada → `CANCELADO` virtual; el resto se devuelve tal cual. **Todo servicio que valide edición, bloqueo de asientos, baja de bus, cancelación o reemplazo recibe el estado efectivo**, nunca `trip.status` directo (se oculta tras `TripRepository`/helpers para que sea difícil de eludir). `now` se inyecta (reloj fijo en pruebas).

*Alternativa descartada*: persistir `EN_CURSO/FINALIZADO` con un cron; obligaría a depender de un proceso para ser correcto.

### 3. Zona horaria sin dependencia nueva

Ecuador es UTC-5 fijo sin horario de verano, por lo que se usa `timezone(timedelta(hours=-5))` en `core/datetime_utils.py` (`ECUADOR_TZ`, `to_ecuador`, `ecuador_today`, `combine_local`). Se evita `zoneinfo` porque en Windows exige el paquete `tzdata`. Todo se persiste en UTC y se reutiliza `as_utc` para SQLite.

### 4. Expansión de frecuencias y generación

- `services/frequency_expander.py` (puro): calcula las salidas diarias (`HORA_FIJA` → 1; `INTERVALO` → `((fin − inicio) // intervalo) + 1`, fin inclusivo) y las fechas efectivas = rango ∩ vigencia filtrado por días.
- `TripGenerationService` valida elegibilidad de ruta y recargo por frecuencia, calcula el total previsto contra el tope de 2.000 antes de insertar y procesa **cada frecuencia en su propia transacción**: consulta los slots existentes `(ruta, scheduled_at, categoría)` en cualquier estado, inserta por lotes de 500 solo los faltantes y, ante `IntegrityError` por carrera, reintenta fila a fila omitiendo como `YA_EXISTE`. Un error inesperado revierte solo ese bloque (`ERROR_INESPERADO`) y se audita con `record_after_rollback`. Devuelve el resumen y un `generation_batch_id` compartido en auditoría.
- La asignación encadenada opcional invoca `TripAssignmentService` sobre los turnos recién creados.

### 5. Asignación, solapamiento y continuidad

- `TripAssignmentService` orquesta las dos modalidades del prototipo (**manual** y **directa en lote**) sobre un núcleo común `_assign(trip, bus, context)`; la asignación aleatoria queda fuera de alcance porque las cooperativas administran internamente sus horarios y asignaciones. Elegibilidad: `REGULAR` solo `EN_SERVICIO`, `EXTRA` solo `EN_REPOSO`, reemplazos `EN_SERVICIO` o `EN_REPOSO` (nunca `INACTIVO`).
- Solapamiento: servicio valida `[departure_at, estimated_arrival_at + margen)` contra turnos del bus en estado efectivo `PROGRAMADO|EN_CURSO` (borde exacto válido). En PostgreSQL se añade restricción de exclusión `EXCLUDE USING gist (bus_id WITH =, tstzrange(departure_at, estimated_arrival_at) WITH &&) WHERE status IN ('PROGRAMADO','EN_CURSO')` (requiere `btree_gist`; la migración la crea solo en PostgreSQL). Con `margen_minutos = 0` coincide con la validación de servicio; activar el margen exigirá recalcular el rango de la restricción.
- Continuidad (`services/trip_continuity.py`, puro): ubicación = `route.destination_id` del último turno previo `PROGRAMADO|EN_CURSO|FINALIZADO` (comparación por `locality_id`); si el último fue `INTERRUMPIDO` → `DESCONOCIDA`. También valida el turno siguiente. Modo fijo `ADVERTENCIA`; devuelve advertencias descriptivas con nombres de localidad entre corchetes (`"El último turno registrado para el bus finaliza en [Destino], pero el turno que intenta asignar inicia en [Origen]."` y `"El destino del turno a generar [Destino] no coincide con el origen del siguiente turno ya asignado al bus [Origen]."`) que el router expone para confirmación explícita y que se auditan.
- Concurrencia: antes de validar se bloquean las filas de los buses con `SELECT ... FOR UPDATE ORDER BY id` y se revalidan estado y solapamiento dentro de la transacción; el mismo bloqueo lo adopta `BusService` al editar estructura (cierra la carrera con `bus_has_trip_history`). En SQLite el bloqueo es no-op; las pruebas de concurrencia son de unidad con ejecución serializada y verifican el orden de bloqueo.
- Turno par: `paired_trip_id` simétrico; toda operación de bus se ejecuta sobre el par dentro de la misma transacción.

### 6. Ciclo de vida, expiración y cierres

- `TripLifecycleService` centraliza transiciones (tabla de transiciones permitidas en `core/trips.py`), cancelación individual/lote y el servicio idempotente `expire_overdue_pending_trips()`: `UPDATE ... WHERE status IN ('PENDIENTE_BUS','PENDIENTE_REPROGRAMACION') AND departure_at <= now` con `FOR UPDATE SKIP LOCKED`, audita con usuario `SISTEMA` y notifica vía guard.
- La ejecución periódica (cada 5 min) usa una tarea `asyncio` iniciada en el `lifespan` de `main.py` con su propia sesión, habilitable por `TRIP_EXPIRATION_ENABLED` (en `Settings` y `.env.example`, desactivada en pruebas). No se agrega APScheduler/Celery. Con varios workers sigue siendo correcta por idempotencia y `SKIP LOCKED`.
- Cierres: funciones puras (`online_sales_closes_at`, `payment_closes_at`, `can_sell_online/at_counter`) con constantes en `core/trips.py`; límites inclusivos (`ahora <= salida - 30 min` para en línea y `ahora <= cierre_pago - 5 min` para reserva sin pagar en ventanilla, con venta directa hasta `ahora < salida`); se exponen en las respuestas del turno y no se almacenan.

### 7. Contingencias y cascada de rutas

- `TripContingencyService` implementa baja normal/de emergencia, interrupción manual, desactivación indefinida y suspensión temporal de ruta, y resolución de turnos afectados (individual y en lote), sin flujo de rescate. Cada acción corre en una única transacción con bloqueo del bus o de los turnos de la ruta.
- `BusService`, `RouteService`, `CooperativaRouteService` y las acciones de suspensión delegan en este servicio (la lógica de turnos no se duplica en routers ni en esos servicios).
- Cascada de ruta general: se agrupa por cooperativa, se audita un evento por cooperativa con el actor real (`ADMIN_GENERAL`) y `cooperativa_id` afectado, y se notifica a los `ADMIN_COOPERATIVA` activos con `NotificationService`.
- Suspensión con `suspension_estimated_end`: una helper efectiva `is_route_effectively_suspended(route, now)` evalúa `route.is_suspended` considerando la suspensión **terminada automáticamente a las `00:00` (hora Ecuador) de `suspension_estimated_end`** (`ecuador_today(now) >= suspension_estimated_end`). Mientras esté vigente, la ruta no aparece en el selector para crear frecuencias ni turnos `EXTRA`, y la reprogramación de turnos `SUSPENSION_RUTA` permite fechas `>= suspension_estimated_end` (sin fecha exige levantar primero). Al reprogramar un turno afectado por `SUSPENSION_RUTA`, la notificación al pasajero indica el nuevo horario y que puede cancelar el reprogramado y reservar en otras rutas alternas si no está de acuerdo.
- Sincronización `bus_seats → trip_seats`: al desactivar un asiento en el bus, pasa a `BLOQUEADO` (`ASIENTO_INACTIVO_BUS`) en turnos futuros tanto si estaba `DISPONIBLE` como si tenía bloqueo `MANUAL`, y `unblock_seat` verifica que el asiento físico siga activo en el bus.
- Limpieza de recargo desactivado: `CooperativaFareService` invoca un método de `TripService` que pone `surcharge_fare_id = NULL` en frecuencias activas (las frecuencias `VIP` sin recargo son rechazadas en el generador hasta asignar uno nuevo) y turnos futuros (pasan a precio general) y devuelve conteos; la notificación sigue usando `get_affected_passengers_for_fare`.

### 8. `TripReservationGuard` real

`get_trip_guard()` pasa a aceptar la sesión (`get_trip_guard(db)`) y los cinco servicios existentes la reciben desde `self.db`, manteniendo el parámetro opcional `trip_guard` para pruebas con guard simulado. Se crea `DatabaseTripReservationGuard` que implementa las consultas de Turnos con estado efectivo (`bus_has_trip_history`, `get_bus_deactivation_impact`, `check_active_trips_or_reservations`) y el método nuevo `route_has_trip_or_frequency_history`, y delega la parte de Reservas en `NoopTripReservationGuard` (vacío/`False`). `NoopTripReservationGuard` se conserva para pruebas.

### 9. API y permisos

Routers `frecuencias_router.py` y `turnos_router.py` (incluye `/api/v1/turnos/afectados`, asignación, asientos, cancelación, contingencias) registrados en `main.py`. Lectura con `require_cooperativa_member`; escritura con `require_active_cooperativa` + `require_role("ADMIN_COOPERATIVA")`; la cooperativa se toma siempre de `current_user.cooperativa_id`. Suspensión de ruta general en `rutas_generales_router` con `require_role("ADMIN_GENERAL")`. DTOs separados por operación (`FrequencyCreate/Update/Response`, `TripGenerateRequest/Summary`, etc.), nunca ORM directo. Si una regla de autorización nueva hace falta, se agrega a `permissions.py`.

### 10. Frontend

`TurnosView.vue` con pestañas «Frecuencias» y «Turnos» (rango inicial hoy–mañana en horario Ecuador), `TurnosAfectadosView.vue` en `turnos/afectados`, componentes en `components/turnos/` (formulario de frecuencia con nota de rutas elegibles, intervalo de 3 dígitos y recargo obligatorio solo en `VIP`; modal de confirmación al desactivar frecuencia; diálogo de generación con 2 dígitos y resumen; asignación manual y directa en lote; reemplazo; croquis del turno con bloqueo de asientos y contraste visual claro; cancelación; baja de emergencia con `CONFIRMAR`; suspensión), `services/turnos.service.ts`, `stores/turnos.store.ts` y composables. Sin asignación aleatoria ni flujos de refuerzo/rescate; el diálogo de turno `EXTRA` refresca buses y muestra únicamente buses `EN_REPOSO`. Acciones de «Buses» y «Rutas» enlazan con los nuevos diálogos. Reutiliza shadcn-vue, tokens Soft Pop, `@lucide/vue`, sin emojis ni colores hardcodeados; las validaciones de frontend son solo ayuda, la fuente de verdad es el backend.

## Risks / Trade-offs

- [Divergencia entre validación de servicio y restricción de exclusión PostgreSQL] → ambas con los mismos estados y rango; pruebas de integración sobre PostgreSQL y servicio como validación primaria en SQLite.
- [`btree_gist` no disponible o sin permisos de `CREATE EXTENSION`] → la migración lo detecta y omite la restricción registrando advertencia; el servicio con `FOR UPDATE` sigue garantizando la regla.
- [Estado guardado obsoleto usado por error en una regla] → acceso solo a través de helpers de estado efectivo y pruebas específicas (turno guardado `PROGRAMADO` ya salido).
- [Corridas de generación pesadas (≈2.000 filas)] → tope por corrida, inserción por lotes y transacción por frecuencia.
- [Tarea periódica en el proceso web] → idempotente y con `SKIP LOCKED`; se puede mover a un worker externo sin cambiar el servicio.
- [Margen de operación futuro > 0] → la restricción de exclusión deberá recalcularse; documentado como evolución.
- [Sustitución del guard afecta a cinco servicios] → firma retrocompatible (`db` opcional) y pruebas existentes con `NoopTripReservationGuard` se mantienen.
- [Reglas de reservas ausentes (reemplazo con reservas, desasignación)] → el guard devuelve vacío hoy; los tests usan guard simulado para cubrir las ramas.

## Migration Plan

1. Migración Alembic encadenada tras `e7c2f8a1b4d5`: crear `frequencies`, `trips`, `trip_seats`, columnas de suspensión en `routes`, índices únicos parciales y checks; en PostgreSQL, extensión `btree_gist` y restricción de exclusión.
2. Desplegar backend con el guard real y la tarea de expiración deshabilitada por defecto; habilitar `TRIP_EXPIRATION_ENABLED` al validar.
3. Desplegar frontend y reemplazar el placeholder de `turnos` en el router.
4. Rollback: `alembic downgrade` elimina las tablas y columnas nuevas; revertir `get_trip_guard` al `Noop` restituye el comportamiento previo (sin turnos existentes no hay pérdida).
5. Actualizar `submodule07.md` (RN-17.6 con baja de emergencia) y sincronizar los specs principales al archivar.

## Open Questions

- Tamaño exacto de lote de inserción y límite de turnos mostrados por página en el listado (se ajustan con datos reales sin cambiar el contrato).
