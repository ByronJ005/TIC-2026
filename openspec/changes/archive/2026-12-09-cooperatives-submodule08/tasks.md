# Tasks

## 1. Fundamentos: constantes, tiempo, modelos y migración

- [x] 1.1 Crear `core/trips.py` con enumeraciones (modo, tipo, estado, categoría, causa, estados de asiento), constantes técnicas (1/30/15 días, tope 2.000, intervalo 10/120/5, margen 0, continuidad `ADVERTENCIA`, cierres 30/10, TTL 5, expiración 5, mínimo 10), tabla de transiciones, `compute_effective_status` y `effective_status_expr`; verificar con `pytest tests/test_trip_state_machine.py` (transiciones válidas/ inválidas, reloj en `08:30` y `10:00`, reloj sin sobrescribir finales y pendientes vencidos virtuales)
- [x] 1.2 Agregar a `core/datetime_utils.py` la zona fija UTC-5 (`ECUADOR_TZ`, `to_ecuador`, `ecuador_today`, `combine_local`); verificar con `pytest tests/test_trip_datetime.py` (llegada que cruza medianoche, conversión UTC↔Ecuador, SQLite naive)
- [x] 1.3 Crear modelos `Frequency`, `Trip`, `TripSeat` y columnas de suspensión en `Route`, registrándolos en `models/__init__.py`; verificar que `tests/test_trip_migration_and_models.py` valida columnas, checks y relaciones
- [x] 1.4 Crear la migración Alembic (tras `e7c2f8a1b4d5`) con índices únicos parciales (operativo e idempotencia, ambos con categoría), checks de enumeraciones, `interval_minutes` y llegada, y en PostgreSQL `btree_gist` + restricción de exclusión por bus; verificar con `alembic upgrade head` y `alembic downgrade -1` sin errores y con tests de integridad (duplicado `REGULAR` activo rechazado, cancelado libera el horario, slot regenerado rechazado, `NORMAL` y `VIP` coexisten)

## 2. Guard real de Turnos

- [x] 2.1 Extender el protocolo `TripReservationGuard` con `route_has_trip_or_frequency_history` y añadirlo a `NoopTripReservationGuard`; verificar en `tests/test_bus_guard.py` que el `Noop` devuelve `False`
- [x] 2.2 Implementar `DatabaseTripReservationGuard(db)` (historial de bus, impacto de baja con turno en curso por estado efectivo, turnos futuros de ruta, historial de ruta/frecuencias) delegando Reservas en el `Noop`, y cambiar `get_trip_guard(db)` con parámetro opcional; verificar con `tests/test_trip_guard.py` (ruta solo con turnos finalizados/cancelados o frecuencia inactiva bloquea; reservas devuelven vacío)
- [x] 2.3 Actualizar los cinco servicios consumidores (`BusService`, `RouteService`, `CooperativaRouteService`, `RoutePricingService`, `CooperativaFareService`) para obtener el guard con `self.db`; verificar que las suites existentes de buses, rutas, precios y tarifas siguen pasando con `pytest`

## 3. Frecuencias (RF-19)

- [x] 3.1 Crear schemas `FrequencyCreate/Update/Response/ListResponse` y validadores (hora, intervalo múltiplo de 5 en 10–120, `hora_fin` inclusiva y ≥ inicio+intervalo, días, vigencia, categoría); verificar con `tests/test_frequency_validators.py` (casos de `CA-143`/`CA-144` y salidas diarias = 65 para `05:00–21:00` cada 15)
- [x] 3.2 Implementar `FrequencyRepository` y `FrequencyService` con elegibilidad de ruta (propia activa o general adoptada activa, con precio, tiempo y no suspendida), recargo activo de la cooperativa, duplicado exacto, edición, bloqueo de ruta con turnos generados, activación/desactivación, listado con filtros y auditoría `TURNOS`; verificar con `tests/test_frequency_service.py` (rutas no elegibles, duplicado, rangos con borde compartido permitidos, ruta bloqueada, desactivar no toca turnos, rechazos auditados)
- [x] 3.3 Crear `frecuencias_router.py` bajo `/api/v1/frecuencias` con permisos (`ADMIN_COOPERATIVA`, cooperativa activa para escritura, solo lectura con cooperativa desactivada) y registrarlo en `main.py`; verificar con `tests/test_frequencies_api.py` (403 por rol, cooperativa ajena y cooperativa desactivada; 201/200 flujos felices)

## 4. Generación y turnos manuales (RF-19)

- [x] 4.1 Implementar `services/frequency_expander.py` (salidas diarias, fechas efectivas por intersección con vigencia y días, omisión de pasadas y cierre de venta de hoy); verificar con `tests/test_frequency_expander.py` (vigencia de 3 días en rango de 30, intervalos, hoy a las `10:00`)
- [x] 4.2 Implementar `TripRepository` y `TripGenerationService` (validación de rango 1–30 y tope 2.000, transacción por frecuencia, inserción por lotes, idempotencia por slot, resultado parcial con motivos, `generation_batch_id` y auditoría); verificar con `tests/test_trip_generation.py` (doble ejecución sin duplicados, borde `09:00` cancelado no se regenera, `NORMAL`+`VIP`, ruta inactiva/sin precio rechazada parcialmente, error inesperado aislado, tope excedido)
- [x] 4.3 Implementar `TripService` para `EXTRA` y `REFUERZO` (motivo 5–200, salida futura, origen `PROGRAMADO` misma fecha local o `INTERRUMPIDO` para rescate), cálculo de llegada, edición/reprogramación con estado efectivo, revalidaciones, motivo y notificación con reservas, y listado con filtros; verificar con `tests/test_trip_service.py` (refuerzo a la misma hora sin violar unicidad, origen `FINALIZADO` rechazado, turno guardado `PROGRAMADO` ya salido no editable, reprogramar hacia hueco cancelado permitido)
- [x] 4.4 Crear `turnos_router.py` (generación, creación manual, edición, listado) con DTOs `TripGenerateRequest/Summary`, `TripCreateExtra/Refuerzo`, `TripUpdate`, `TripResponse` y registrarlo en `main.py`; verificar con `tests/test_trips_api.py` (permisos 403 y flujos de `CA-145` a `CA-149`)

## 5. Asignación de buses e inventario de asientos (RF-20)

- [x] 5.1 Implementar `services/trip_continuity.py` (ubicación lógica por `locality_id`, `DESCONOCIDA` tras `INTERRUMPIDO`, turno siguiente, modos) y `services/bus_selector.py` (orden cronológico, menor carga diaria, desempate con semilla inyectable, exclusión de incompatibles); verificar con `tests/test_trip_continuity.py` y `tests/test_bus_selector.py` (`28` de `40`, reparto equitativo, bus excluido por ubicación)
- [x] 5.2 Implementar `TripAssignmentService` (elegibilidad por tipo de turno, solapamiento `[salida, llegada+margen)` con borde válido, continuidad con advertencia, manual, directa en lote y aleatoria con resultados parciales, bloqueo `FOR UPDATE` ordenado por `id`, auditoría por turno con lote); verificar con `tests/test_trip_assignment.py` (`CA-150` a `CA-154`, `EN_REPOSO` solo en `REFUERZO`, orden de bloqueo de buses, estructura de bus coordinada)
- [x] 5.3 Implementar turno par, reemplazo (capacidad `>=` siempre y asientos para reservas), desasignación sin reservas y bloqueo en `EN_CURSO`; verificar con `tests/test_trip_replacement_and_pairs.py` (`CA-155`, par atómico, cancelar uno rompe enlace, reemplazo sin bus elegible sugiere cancelar)
- [x] 5.4 Implementar `TripSeatService` (creación del inventario al asignar con `38 DISPONIBLE` + `2 BLOQUEADO`, regeneración al reemplazar, bloqueo/desbloqueo manual con motivo ≤ 200, mínimo 10 no bloqueados, solo `PROGRAMADO` efectivo, sincronización desde `bus_seats`) y conectarlo a la activación/desactivación de asientos en `BusService`; verificar con `tests/test_trip_seats.py` (`CA-156`, `CA-157`, bloqueo `MANUAL` intacto, turno en curso rechazado)
- [x] 5.5 Agregar endpoints de asignación, reemplazo, desasignación, par y asientos del turno en `turnos_router.py`; verificar con `tests/test_trip_assignment_api.py` (HTTP 403 otra cooperativa, 422 buses no elegibles, advertencia de continuidad con confirmación)

## 6. Ciclo de vida y contingencias (RF-21)

- [x] 6.1 Implementar `TripLifecycleService` (transiciones, cancelación individual y en lote con motivo 5–200, `expire_overdue_pending_trips()` idempotente con `SISTEMA`, ventanas de venta/pago y TTL mínimo) y exponer ventanas en `TripResponse`; verificar con `tests/test_trip_lifecycle.py` (`CA-158` a `CA-160`, doble ejecución sin duplicar auditoría, `13:35`/`13:46`/agotamiento)
- [x] 6.2 Registrar la tarea periódica de expiración en el `lifespan` de `main.py` con `TRIP_EXPIRATION_ENABLED` en `core/config.py` y `.env.example` (desactivada en tests); verificar con `tests/test_trip_expiration_task.py` y arranque de la app con la variable en `false` y `true`
- [x] 6.3 Implementar `TripContingencyService` (baja normal, baja de emergencia con `CONFIRMAR` y motivo 10–200, interrupción manual con ubicación `DESCONOCIDA`, rescate, auditoría `BAJA_EMERGENCIA`/`INTERRUMPIR`) e integrarlo en `BusService` y `buses_router`; verificar con `tests/test_trip_contingencies_bus.py` (`CA-161`, `CA-162`, turno guardado `PROGRAMADO` ya salido tratado como en curso) y que los tests de `bus_service` existentes siguen pasando
- [x] 6.4 Agregar suspensión/levantamiento de ruta (columnas, servicios y endpoints en rutas de cooperativa y generales con `ADMIN_GENERAL`), desactivación con efectos sobre turnos y frecuencias, cascada por cooperativa con auditoría y notificación, y bloqueo de Origen/Destino con `route_has_trip_or_frequency_history`; verificar con `tests/test_trip_contingencies_routes.py` (`CA-163`, ruta general en dos cooperativas, turno en curso exige emergencia) y suites de rutas existentes
- [x] 6.5 Implementar resolución de turnos afectados (listado con filtros, reemplazo, cambio de fecha/hora con regla de `fecha_estimada_fin`, reanudación válida solo en `SUSPENSION_RUTA`, cancelación y resolución en lote con resultados parciales) y endpoints `/api/v1/turnos/afectados`; verificar con `tests/test_affected_trips.py` (`CA-164`, reanudación inválida en tres casos, lote desplazado 2 días)
- [x] 6.6 Integrar la limpieza de `surcharge_fare_id` en frecuencias activas y turnos futuros al desactivar un `RECARGO` en `CooperativaFareService` con conteos y auditoría; verificar con `tests/test_surcharge_fare_cleanup.py` (generador ya no rechaza por tarifa inválida, boletos conservan monto)
- [x] 6.7 Cubrir permisos transversales (`CA-165`): rol, cooperativa ajena y cooperativa desactivada en frecuencias, turnos, asignaciones, asientos y contingencias; verificar con `tests/test_trips_permissions.py`

## 7. Frontend

- [x] 7.1 Crear `services/turnos.service.ts` (con tipos TypeScript estrictos), `stores/turnos.store.ts` y composables (`useFrequencies`, `useTrips`, `useTripGeneration`, `useTripAssignment`, `useAffectedTrips`); verificar con `npm run test:unit` (stores y composables, sin llamadas HTTP en componentes)
- [x] 7.2 Construir `TurnosView.vue` con pestañas «Frecuencias» y «Turnos», formulario de frecuencia (modo, intervalo, días, vigencia, categoría, recargo), listados con filtros y mensaje de cooperativa desactivada; reemplazar el placeholder en `router/index.ts`; verificar con pruebas de componente y `npm run lint`
- [x] 7.3 Construir los diálogos de generación (rango 1–30, tope y resumen creados/omitidos/rechazados), turno `EXTRA`/`REFUERZO`, edición/reprogramación y cancelación individual/en lote; verificar con pruebas de componente (validación de rango, resumen parcial, motivos 5–200)
- [x] 7.4 Construir los diálogos de asignación (manual con advertencias, directa en lote, aleatoria con informe), reemplazo (solo buses con capacidad `>=`), desasignación y croquis del turno con bloqueo/desbloqueo de asientos; verificar con pruebas de componente (lista filtrada, aviso de continuidad, mínimo de 10)
- [x] 7.5 Construir `TurnosAfectadosView.vue` (`/dashboard/turnos/afectados`) con filtros y resolución individual/en lote, y los diálogos de baja normal con redirección, baja de emergencia (`CONFIRMAR`, motivo 10–200), interrupción, rescate y suspensión/levantamiento de ruta en «Buses» y «Rutas» (cooperativa y generales); verificar con pruebas de componente y `npm run lint` sin colores hardcodeados ni emojis

## 8. Integración y documentación

- [x] 8.1 Ejecutar la suite completa (`pytest` en backend y `npm run test:unit` + `npm run lint` en frontend) y verificar que no hay regresiones en Seguridad, Cooperativas, Rutas, Precios y Buses
- [x] 8.2 Recorrer manualmente los flujos de [submodule08_extra_tests.md](../../requirements/cooperatives/submodule08_extra_tests.md) y los `CA-142` a `CA-165` contra PostgreSQL (incluida la restricción de exclusión y la tarea de expiración) y anotar el resultado en el checklist
- [x] 8.3 Actualizar `submodule07.md` (RN-17.6 con baja de emergencia y guard real), `.env.example` y la documentación de comandos si cambian, y verificar que no quedan referencias a `NoopTripReservationGuard` como guard por defecto

## 9. Refinamiento del prototipo (delta de actualización)

- [x] 9.1 Backend: eliminar asignación aleatoria (`services/bus_selector.py`, endpoint `/api/v1/turnos/asignar-lote-aleatorio`, opción `ALEATORIA` en generación y `TripAssignmentService`), eliminar endpoint/flujo de `REFUERZO` y rescate, y restringir la asignación de turnos `EXTRA` exclusivamente a buses en estado `EN_REPOSO`
- [x] 9.2 Backend: formatear advertencias de continuidad con nombres de localidad entre corchetes (`[Destino]` y `[Origen]`) y corregir `TripSeatService` para que desactivar un asiento del bus prevalezca sobre bloqueos `MANUAL` (`ASIENTO_INACTIVO_BUS`) e impida desbloquearlo en el turno mientras siga inactivo en el bus
- [x] 9.3 Backend: implementar levantamiento automático efectivo de suspensión temporal de ruta al llegar las `00:00` (hora Ecuador) de `suspension_estimated_end` (en elegibilidad de rutas y listado de rutas), permitir reprogramar turnos `SUSPENSION_RUTA` desde `>= suspension_estimated_end`, y actualizar el mensaje de notificación al reprogramar por `SUSPENSION_RUTA` indicando el nuevo horario y la opción de cancelar y reservar en rutas alternas
- [x] 9.4 Frontend: agregar modal de confirmación informativo al desactivar una frecuencia, eliminar toda referencia UI/servicio/store a asignación aleatoria, `REFUERZO` y rescate, refrescar buses al abrir turno `EXTRA` mostrando solo buses `EN_REPOSO`, filtrar rutas suspendidas efectivamente en el catálogo, y mejorar el contraste visual entre asientos disponibles y bloqueados en `TripSeatsDialog.vue`
- [x] 9.5 Pruebas y validación: actualizar y ejecutar las suites completas de backend (`pytest`) y frontend (`npm run test:unit`, `npm run lint`, `npm run type-check`) y validar el cambio con `openspec validate`

## 10. Mejoras

- [x] 10.1 Actualizar el mensaje de interrupción previa en `services/trip_continuity.py` incluyendo ruta y fecha/hora (hora Ecuador `DD-MM-YYYY HH:MM`): `"El turno previo del bus ({Origen} a {Destino} {fecha_hora}) sufrió una interrupción, asegúrese de que el bus se encuentre disponible antes de asignar el nuevo turno."`
- [x] 10.2 Actualizar los mensajes de continuidad en `services/trip_continuity.py` quitando los corchetes `[]` e incluyendo ruta y fecha/hora del turno previo o siguiente: `"El destino del turno a generar: {Destino} no coincide con el origen del siguiente turno ya asignado al bus ({Origen_sig} a {Destino_sig} {fecha_hora_sig})."` y `"El último turno registrado para el bus finaliza en: {Destino_prev} ({Origen_prev} a {Destino_prev} {fecha_hora_prev}), pero el turno que intenta asignarle inicia en {Origen}."`
- [x] 10.3 Actualizar las aserciones en `tests/test_trip_continuity.py` y las plantillas de mensaje en `submodule08.md` y `specs/trip-bus-assignment/spec.md`, y ejecutar `pytest` para verificar

## Workflow follow-up

- Sincronizar los specs delta con `openspec/specs` y archivar el cambio cuando la revisión del proyecto lo permita.
