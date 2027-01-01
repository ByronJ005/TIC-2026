# Tasks

## 1. Modelo de Datos, Dominio y Migración (Backend)

- [x] 1.1 Crear constantes, enums y lógica pura de dominio en `backend/src/core/reservations.py` (estados `RESERVADA`/`CONFIRMADA`/`CANCELADA`/`EXPIRADA`, límite `1..6` asientos, generador de código único `BY-XXXXXX`, cálculo de boleto con `round_up_to_step` y validación de documentos duplicados en la misma reserva) y verificar con pruebas unitarias en `backend/tests/test_reservations_domain.py` (`pytest backend/tests/test_reservations_domain.py`).
- [x] 1.2 Crear los modelos SQLAlchemy `Reservation` y `ReservationPassenger` en `backend/src/models/reservation.py` (con constraints de unicidad, rango `1..6` e índices), registrarlos en `backend/src/models/__init__.py` y generar la migración Alembic correspondiente; verificar ejecutando `alembic upgrade head` (o creación de esquema en SQLite en tests) sin errores.
- [x] 1.3 Agregar variables de configuración en `backend/src/core/config.py` y `backend/.env.example` para rate limiting de reservas (`RESERVATION_RATE_LIMIT_MAX_ATTEMPTS`, `RESERVATION_RATE_LIMIT_WINDOW_SECONDS`) y tarea periódica de expiración (`RESERVATION_EXPIRATION_ENABLED`, `RESERVATION_EXPIRATION_INTERVAL_SECONDS`), verificando que la aplicación cargue la configuración por defecto sin errores.

## 2. Concurrencia, Rate Limiting, SSE y Servicios de Reserva (Backend)

- [x] 2.1 Implementar `SlidingWindowRateLimiter` en `backend/src/core/rate_limiter.py` y `SeatEventBroker` (pub/sub SSE por `trip_id` con `asyncio.Queue`) en `backend/src/core/seat_events.py`, verificando su comportamiento (límites, ventanas, suscripción/publicación y limpieza) con pruebas unitarias en `backend/tests/test_rate_limiter_and_seat_events.py`.
- [x] 2.2 Implementar `ReservationRepository` en `backend/src/repositories/reservation_repository.py` (bloqueo de `TripSeat` con `with_for_update()` ordenado por `seat_number ASC`, inserción de reserva y ocupantes, consulta de reservas por usuario y consulta de reservas vencidas) y DTOs Pydantic en `backend/src/schemas/reservation_schemas.py` reutilizando validadores de `schemas/validators.py` (cédula, pasaporte, nombres, correo, celular obligatorio de `10` dígitos).
- [x] 2.3 Implementar `ReservationService` en `backend/src/services/reservation_service.py` cubriendo: creación atómica (`409` con `conflicting_seats` y rollback completo si algún asiento deja de estar `DISPONIBLE`, bloqueo defensivo si el turno carece de precio, congelamiento de tarifas y notificación in-app), consulta de reservas propias sin filtro por cooperativa y `expire_overdue_reservations` (idempotente, transición `RESERVADA → EXPIRADA`, liberación de `TripSeat` a `DISPONIBLE`, notificación in-app y publicación SSE).
- [x] 2.4 Exponer `reservas_router.py` (`POST /api/v1/reservas`, `GET /api/v1/reservas/mias`, `GET /api/v1/reservas/{reservation_id}` protegidos con `require_role("PASAJERO")` y rate limiting `429`), extender `catalogo_router.py` con `GET /api/v1/catalogo/turnos/{trip_id}/tarifas` y `GET /api/v1/catalogo/turnos/{trip_id}/asientos/stream` (SSE), invocar expiración bajo demanda en `PublicTripSearchService.get_public_trip_seat_map` y registrar `reservas_router` + tarea periódica de expiración en `backend/src/main.py`.
- [x] 2.5 Crear pruebas de integración en `backend/tests/test_reservations_api.py` cubriendo `CA-167`, `CA-168`, `CA-169`, `CA-170`, `CA-171`, acceso con roles combinados, privacidad de historial, turno sin precio configurado y stream/eventos SSE; verificar con `pytest`.

## 3. Servicios, Store, Validadores y Stream SSE (Frontend)

- [x] 3.1 Crear `frontend/src/services/reservas.service.ts` (`getTripFares`, `createReservation`, `getMyReservations`, `getReservationById`, `getSeatMapStreamUrl`) y extender `frontend/src/lib/reservas-validators.ts` con constantes (`MAX_SEATS_PER_RESERVATION = 6`), cálculo de tarifa con redondeo al múltiplo superior de `$0.05` y validadores de ocupantes/documentos duplicados/teléfono obligatorio del titular.
- [x] 3.2 Extender `frontend/src/stores/reservas.store.ts` para gestionar `bookingStep` (`1 | 2 | 3`), `selectedSeatNumbers`, `tripFares`, `lastCreatedReservation`, `myReservations` y sincronización en vivo de cambios de asientos; crear `frontend/src/composables/useSeatMapStream.ts` (conexión `EventSource`, reconexión y retiro automático de asientos preseleccionados si son tomados por otro usuario).
- [x] 3.3 Crear `frontend/src/composables/useReservationBooking.ts` (formularios de titular con autocompletado desde `profile.store`/`auth.store` y acompañantes, desglose de precios y manejo de errores `409`/`422`/`429`) y `frontend/src/composables/useReservationHistory.ts` (carga y filtro por estado de reservas); añadir pruebas unitarias en `frontend/src/__tests__/reservas-booking-store-and-validators.spec.ts` y verificar con `npm run test:unit`.

## 4. Interfaz de Usuario — Paso 2 Interactivo, Paso 3, Comprobante e Historial (Frontend)

- [x] 4.1 Actualizar `frontend/src/components/reservas/TripSeatMapStep.vue`, `frontend/src/composables/useSeatMapView.ts` y `frontend/src/components/reservas/ReservasBreadcrumb.vue` para habilitar selección/deselección interactiva de `1` a `6` asientos con estado visual `Seleccionado` (tokens semánticos Soft Pop + `@lucide/vue`), panel lateral de resumen con aviso de no bloqueo previo, suscripción SSE en tiempo real y transición al paso `3. Ocupantes y confirmación`.
- [x] 4.2 Crear `frontend/src/components/reservas/OccupantsConfirmStep.vue` siguiendo la estructura del prototipo y el tema Soft Pop: encabezado del turno y asientos asignados, formularios de titular (botón autocompletar perfil + celular obligatorio) y acompañantes (`CEDULA`/`PASAPORTE`), selector de tarifa con recordatorio de documentación en ventanilla cuando aplica, resumen final con desglose, aviso de exclusión de tasas del terminal, botón **"Registrar reserva"** y manejo visual de conflictos `409` / rate limit `429`.
- [x] 4.3 Crear `frontend/src/components/reservas/ReservationReceiptCard.vue` (comprobante inmediato en estado `RESERVADA`, código, plazo límite de pago y acciones **"Ver croquis actualizado"** e **"Ir a Mis reservas"**) y `frontend/src/components/reservas/ReservationHistoryTab.vue` (listado en modo consulta con filtros por estado), integrándolos en `frontend/src/views/ReservasView.vue` y actualizando el refresco de notificaciones in-app (`notificaciones.store`).
- [x] 4.4 Añadir y actualizar pruebas de componentes/vista en `frontend/src/__tests__/reservas-booking-flow.spec.ts` (y ajustar `frontend/src/__tests__/reservas-components-and-view.spec.ts` al croquis interactivo y pestaña Historial activa), verificando con `npm run test:unit` y `npm run lint`.

## 5. Verificación Integral

- [x] 5.1 Ejecutar la suite completa de backend (`pytest`) y frontend (`npm run test:unit` y `npm run lint`) verificando que todos los tests existentes y nuevos pasen sin regresiones ni advertencias de tipos.

## Workflow follow-up

- Archivar el cambio con `/opsx-archive` una vez completada la implementación y revisión.
- Actualizar la matriz de casos de prueba si se solicita después de la verificación manual.
