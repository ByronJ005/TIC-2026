# Proposal

## Why

El Administrador de Cooperativa ya gestiona rutas, precios, tarifas, buses y asientos, pero el ítem **"Turnos"** de su menú sigue siendo un placeholder. Sin turnos no existe oferta de viajes que los pasajeros y la ventanilla puedan reservar, y los puntos de enlace dejados por los Submódulos 05, 06 y 07 (`TripReservationGuard`, baja de bus con turnos, bloqueo estructural, notificación por tarifa desactivada) siguen devolviendo "sin asociaciones". Este cambio implementa el Submódulo 08 de [submodule08.md](../../requirements/cooperatives/submodule08.md) (RF-19, RF-20 y RF-21) y habilita el módulo de Reservas.

## What Changes

- **Frecuencias y generación de turnos (RF-19)** en `/dashboard/turnos`, exclusiva de `ADMIN_COOPERATIVA` y acotada a su cooperativa:
  - Frecuencias `HORA_FIJA` o `INTERVALO` (múltiplo de 5 entre 10 y 120 min, `hora_fin` inclusiva, mínimo 2 salidas) con días de la semana, vigencia, categoría `NORMAL` (sin recargo) o `VIP` (tarifa `RECARGO` activa obligatoria) de la cooperativa; solo sobre rutas elegibles (propia activa o general adoptada activa, con precio, con tiempo estimado y no suspendida efectivamente). Al desactivar una frecuencia se muestra un modal de confirmación indicando que no altera los turnos ya generados.
  - Generación masiva de turnos `REGULAR` (`PENDIENTE_BUS`) de 1 a 30 días (por defecto 15, tope 2.000 turnos por corrida), idempotente, con resultado parcial por frecuencia y resumen (creados / omitidos / rechazados).
  - Turnos manuales `EXTRA` (motivo 5–200 caracteres, único tipo de turno manual del prototipo, elegible solo con buses `EN_REPOSO`), edición y reprogramación de turnos `PENDIENTE_BUS`/`PROGRAMADO`, llegada estimada con fecha completa (cruce de medianoche).
  - Unicidad `REGULAR` por `(cooperativa, ruta, salida, categoría)` excluyendo cancelados e idempotencia del generador por `(cooperativa, ruta, hora programada, categoría)` en cualquier estado.
- **Asignación de buses e inventario de asientos (RF-20)**:
  - Asignación manual y directa en lote (sin asignación aleatoria, fuera de alcance del prototipo porque las cooperativas administran internamente sus horarios y asignaciones); elegibilidad por estado del bus (`REGULAR` solo `EN_SERVICIO`; `EXTRA` solo `EN_REPOSO`; reemplazos `EN_SERVICIO` o `EN_REPOSO`), solapamiento `[salida, llegada + margen)`, continuidad de ubicación (`ADVERTENCIA` por defecto con localidades entre corchetes `[Destino]`/`[Origen]`, ubicación `DESCONOCIDA` tras interrupción), turno par ida/retorno opcional, reemplazo con `capacidad_nueva >= capacidad_original`, desasignación sin reservas y concurrencia con `SELECT ... FOR UPDATE` ordenado por `id`.
  - Inventario `trip_seats` copiado del bus al asignar (`Activo → DISPONIBLE`, `Inactivo → BLOQUEADO`), bloqueo/desbloqueo manual con mínimo de 10 no bloqueados y sincronización con «Gestionar asientos» del bus (prevaleciendo `ASIENTO_INACTIVO_BUS` sobre bloqueos `MANUAL`).
- **Ciclo de vida y contingencias (RF-21)**:
  - Máquina de estados de 7 estados con **estado efectivo por reloj** (hora de Ecuador) usado por todas las reglas, tarea idempotente `expire_overdue_pending_trips()` cada 5 min, cierres de venta (30 min en línea inclusive, 10 min de pago, TTL mínimo 5 min) derivados y no almacenados, cancelación individual y en lote.
  - Baja normal de bus con turnos futuros (→ `PENDIENTE_REPROGRAMACION`), **baja de emergencia** con turno en curso (→ `INTERRUMPIDO`, sin rescates); desactivación indefinida (hasta nuevas disposiciones) y **suspensión temporal de rutas** (levantada automáticamente a las `00:00` hora Ecuador de `fecha_estimada_fin`, con cascada del `ADMIN_GENERAL` hacia las cooperativas adoptantes).
  - Vista **«Turnos afectados»** (`/dashboard/turnos/afectados`) con reemplazo de bus, cambio de fecha/hora (permitiendo fechas `>= fecha_estimada_fin` en ruta suspendida y notificando el nuevo horario con opción de rutas alternas), reanudación y cancelación, individual y en lote.
  - Implementación real de `TripReservationGuard` para Turnos (nuevo método `route_has_trip_or_frequency_history`), manteniendo en vacío la parte de Reservas.
- **Integraciones con submódulos previos**: baja de bus (Sub. 07) con turnos y emergencia, sincronización `bus_seats → trip_seats`, desactivación/suspensión de rutas y bloqueo de Origen/Destino por historial (Sub. 05), limpieza de `tarifa_recargo_id` y notificación al desactivar un `RECARGO` (Sub. 06).
- **Auditoría** bajo el módulo `TURNOS` para frecuencias, generaciones (con identificador de lote), asignaciones, transiciones, bloqueos, contingencias y acciones del actor `SISTEMA`.
- El ítem **"Turnos"** deja de ser placeholder y pasa a la vista real.

**BREAKING (interno)**: `NoopTripReservationGuard` deja de ser el guard por defecto para la parte de Turnos; el protocolo `TripReservationGuard` gana el método `route_has_trip_or_frequency_history`.

## Capabilities

### New Capabilities
- `trip-frequencies`: alta, edición, estados, listado y elegibilidad de rutas de las frecuencias (plantillas) de salida, con recargo y auditoría.
- `trip-scheduling`: generación masiva de turnos desde frecuencias, turnos manuales `EXTRA`, edición y reprogramación, llegada estimada, unicidad e idempotencia, listado con filtros y auditoría.
- `trip-bus-assignment`: asignación manual y directa en lote de buses, elegibilidad (`REGULAR` solo `EN_SERVICIO`, `EXTRA` solo `EN_REPOSO`, reemplazos `EN_SERVICIO`/`EN_REPOSO`), solapamiento, continuidad con mensajes descriptivos, turno par, reemplazo, desasignación, concurrencia y auditoría.
- `trip-seat-inventory`: inventario de asientos por turno, bloqueo/desbloqueo manual, mínimo operativo y sincronización con los asientos del bus.
- `trip-lifecycle`: máquina de estados, estado efectivo por reloj, expiración de pendientes vencidos, cierres de venta y de pago derivados, cancelación individual y en lote y parámetros técnicos fijos.
- `trip-contingencies`: baja normal y de emergencia de bus, interrupción, desactivación indefinida y suspensión temporal de rutas (con levantamiento automático a las `00:00` de `fecha_estimada_fin` y cascada), vista «Turnos afectados» y `TripReservationGuard` real de Turnos.

### Modified Capabilities
- `bus-management`: la baja con turno en curso ofrece baja de emergencia, la baja con turnos futuros ejecuta el flujo real de `PENDIENTE_REPROGRAMACION`, y el bloqueo estructural y el guard dejan de ser por defecto vacíos.
- `bus-seat-management`: activar o desactivar un asiento del bus se sincroniza con los inventarios de sus turnos futuros.
- `cooperative-routes`: desactivar una ruta (específica o adoptada) aplica los efectos sobre turnos y frecuencias, se agrega «Suspender ruta»/«Levantar suspensión» y el bloqueo de Origen/Destino considera historial de turnos y frecuencias.
- `general-routes`: desactivar o suspender una ruta general afecta turnos y frecuencias de todas las cooperativas adoptantes (con auditoría y notificación por cooperativa) y el bloqueo de Origen/Destino considera historial de turnos y frecuencias.
- `cooperative-fares`: al desactivar una tarifa `RECARGO` se limpia en frecuencias activas y turnos futuros y se notifica a los pasajeros con reservas futuras.
- `module-access-by-role`: el módulo "Turnos" del `ADMIN_COOPERATIVA` muestra la gestión real y no el placeholder.

## Impact

- **Backend** (`backend/src`): nuevos modelos `Frequency`, `Trip`, `TripSeat` y campos de suspensión en `Route`; repositorios, servicios (frecuencias, generador, asignación, ciclo de vida, contingencias, inventario), DTOs, routers `/api/v1/turnos`, `/api/v1/frecuencias` y `/api/v1/turnos/afectados`, reglas nuevas en `core/permissions.py`, constantes en `core/trips.py`, implementación real en `services/trip_guard.py`, integración en `bus_service`, `route_service`, `cooperativa_route_service`, `cooperativa_fare_service`, tarea periódica de expiración registrada en el ciclo de vida de `main.py` (sin dependencias nuevas) y migraciones Alembic (índices únicos parciales, check constraints y restricción de exclusión en PostgreSQL).
- **Frontend** (`frontend/src`): vistas `TurnosView` (pestañas Frecuencias y Turnos) y `TurnosAfectadosView`, diálogos de generación, asignación, reemplazo, bloqueo de asientos, baja de emergencia y suspensión de ruta (shadcn-vue, tokens Soft Pop, `@lucide/vue`), `turnos.service.ts`, stores/composables y reemplazo del placeholder del router.
- **Datos**: nuevas tablas y registros de auditoría; ninguna dependencia nueva.
- **Tests**: unitarios de validadores de frecuencia, expansión de intervalos y zona horaria, idempotencia, solapamiento y continuidad, máquina de estados y reloj, concurrencia, permisos (403 por rol, cooperativa ajena y desactivada) y pruebas de componentes del frontend; checklist complementario en [submodule08_extra_tests.md](../../requirements/cooperatives/submodule08_extra_tests.md).
- **Fuera de alcance**: asignación aleatoria de buses (las cooperativas gestionan internamente sus horarios y asignaciones), turnos de refuerzo y rescate diferenciados, módulo de Reservas (reasignación y notificación real de pasajeros, expiración de reservas, congelación de monto), calendario de feriados, salida real en andén, configuración de parámetros por UI, documentación de buses y asignación de personal.
