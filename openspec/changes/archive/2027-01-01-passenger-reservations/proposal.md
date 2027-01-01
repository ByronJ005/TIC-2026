# Proposal

## Why

El Submódulo 09 dejó operativa la búsqueda de turnos y la visualización en modo solo lectura del croquis de asientos, dejando pendiente la creación real de reservas y el seguimiento de su estado. Con el Submódulo 10 (**RF-25** y **RF-26**) completamos el flujo de reserva de extremo a extremo para el pasajero, garantizando consistencia atómica contra sobreventas, actualización en tiempo real del croquis y liberación automática de reservas vencidas.

## What Changes

- **Selección interactiva y tiempo real en el croquis (`2. Asientos`):** se habilita la selección/deselección de `1` a `6` asientos en estado `DISPONIBLE` sin bloqueo previo, se incorpora el estado visual `Seleccionado`, el panel lateral de resumen con aviso de no bloqueo previo y la suscripción Server-Sent Events (SSE) por turno para reflejar cambios de asientos en tiempo real.
- **Paso `3. Ocupantes y confirmación` y creación atómica de reservas (RF-25):**
  - Formularios por asiento seleccionado con autocompletado desde el perfil para el titular (teléfono celular de `10` dígitos obligatorio) y registro de acompañantes con `CEDULA` o `PASAPORTE`, impidiendo documentos duplicados dentro de la misma reserva.
  - Selector de tarifa por ocupante (Tarifa Regular, Tarifas Preferenciales Nacionales del `50%` y tarifas activas de `DESCUENTO` de la cooperativa del turno), cálculo con redondeo comercial hacia arriba al múltiplo de `$0.05` congelado en la reserva, recordatorio de documentación en ventanilla cuando aplica y aviso de exclusión de tasas de terminal.
  - Endpoint autenticado `POST /api/v1/reservas` con rate limiting por usuario (HTTP `429`), bloqueo pesimista `SELECT ... FOR UPDATE` ordenado por `seat_number` (HTTP `409` sin reserva parcial ante conflicto), generación de código único, transición de `TripSeat` a `RESERVADO` y notificación in-app.
- **Estado `RESERVADA`, comprobante, pestaña `Historial` y liberación automática (RF-26):**
  - Comprobante digital inmediato tras confirmar con estado `RESERVADA`, código único, desglose, plazo límite de pago (`payment_closes_at = departure_at - 10 min`) y accesos al croquis actualizado e historial.
  - Habilitación de la pestaña `Historial` en modo consulta (`GET /api/v1/reservas/mias`) mostrando todas las reservas del pasajero autenticado sin filtrar por cooperativa.
  - Proceso idempotente de expiración automática (`expire_overdue_reservations`) ejecutado periódicamente en el `lifespan` de FastAPI y bajo demanda al consultar croquis, crear reserva o ver historial: transiciona `RESERVADA → EXPIRADA`, libera `TripSeat` (`RESERVADO → DISPONIBLE`), emite evento SSE y registra notificación in-app.

## Capabilities

### New Capabilities
- `passenger-reservation-creation`: Creación transaccional de reservas de pasajero (RF-25) con datos de ocupantes, selección y cálculo de tarifas por boleto, control de concurrencia atómico, rate limiting, comprobante digital y notificación in-app.
- `passenger-reservation-status`: Visualización del estado de reservas en comprobante e `Historial`, actualización en tiempo real del croquis mediante SSE y liberación automática de reservas vencidas al cumplirse `payment_closes_at` (RF-26).

### Modified Capabilities
- `passenger-seat-map-view`: Evoluciona el paso `2. Asientos` de solo visualización a selección interactiva de `1` a `6` asientos con estado `Seleccionado`, panel lateral de resumen, aviso de no bloqueo previo, actualización en tiempo real vía SSE y transición al paso `3. Ocupantes y confirmación`.

## Impact

- **Base de datos (Alembic + SQLAlchemy):** nuevas tablas `reservations` y `reservation_passengers` con índices y constraints de integridad referencial hacia `users`, `trips`, `trip_seats`, `national_fares` y `cooperativa_fares`.
- **Backend (`backend/src/`):**
  - Nuevos módulos: `models/reservation.py`, `core/reservations.py`, `core/rate_limiter.py`, `core/seat_events.py`, `repositories/reservation_repository.py`, `schemas/reservation_schemas.py`, `services/reservation_service.py`, `api/v1/reservas_router.py`.
  - Actualizaciones: `api/v1/catalogo_router.py` (endpoint SSE de asientos + tarifas públicas elegibles por turno), `services/public_trip_search_service.py` (expiración bajo demanda antes de leer croquis), `main.py` (registro de `reservas_router` y tarea periódica de expiración de reservas en `lifespan`).
- **Frontend (`frontend/src/`):**
  - Nuevos módulos: `services/reservas.service.ts`, `composables/useReservationBooking.ts`, `composables/useReservationHistory.ts`, `composables/useSeatMapStream.ts`, `components/reservas/OccupantsConfirmStep.vue`, `components/reservas/ReservationReceiptCard.vue`, `components/reservas/ReservationHistoryTab.vue`.
  - Actualizaciones: `stores/reservas.store.ts`, `views/ReservasView.vue`, `components/reservas/ReservasBreadcrumb.vue`, `components/reservas/TripSeatMapStep.vue`, `composables/useSeatMapView.ts`, `lib/reservas-validators.ts`.
- **Dependencias:** cero dependencias nuevas requeridas (SSE nativo de FastAPI/Starlette + `EventSource` nativo del navegador + PostgreSQL `SELECT ... FOR UPDATE`).
