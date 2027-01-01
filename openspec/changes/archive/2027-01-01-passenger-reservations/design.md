# Design

## Context

El proyecto BoletoYa cuenta con un backend en FastAPI + SQLAlchemy + PostgreSQL (con arquitectura `Router → Service → Repository → PostgreSQL`) y un frontend en Vue 3 + TypeScript + Pinia + shadcn-vue (tema Soft Pop, iconografía `@lucide/vue`).

El Submódulo 09 ya implementó el catálogo público (`catalogo_router.py`), la vista `ReservasView.vue` con las pestañas `Reservar`, `Historial` (pendiente) y `Cooperativas`, el breadcrumb de 3 pasos (`1. Salidas` → `2. Asientos` → `3. Ocupantes y confirmación`) y el croquis de asientos por piso en modo solo lectura (`TripSeatMapStep.vue`). Además, `backend/src/main.py` ya dispone de un bucle periódico `lifespan` para expiración de turnos, `backend/src/core/trips.py` define `CIERRE_PAGO_MINUTOS = 10` y `compute_sales_windows`, `backend/src/core/pricing.py` expone `round_up_to_step`, y `backend/src/services/notification_service.py` gestiona notificaciones in-app. Ver `proposal.md` para la motivación y alcance.

## Goals / Non-Goals

**Goals:**
- Garantizar consistencia estricta contra sobreventas y deadlocks al crear reservas concurrentes sobre los mismos asientos en PostgreSQL.
- Mantener la arquitectura por capas obligatoria y cero dependencias externas nuevas (sin Redis, brokers ni librerías adicionales).
- Actualizar el croquis de asientos en tiempo real vía SSE ante creación y expiración de reservas, degradando limpiamente a refresco manual/on-demand si la conexión SSE se interrumpe.
- Congelar snapshots de precio y tarifa por boleto y ejecutar la liberación automática de reservas vencidas de forma idempotente (periódica + bajo demanda).
- Mantener compatibilidad completa con pruebas automatizadas en SQLite (tests unitarios/integración) y PostgreSQL (producción).

**Non-Goals:**
- Bloqueo temporal (hold) de asientos al hacer clic en el croquis.
- Cancelación manual de reservas por el pasajero y confirmación/venta en ventanilla por `SECRETARIA_COOPERATIVA` (siguientes submódulos).
- Notificaciones por correo electrónico al crear/expirar reservas (solo in-app en este submódulo).
- Despliegue multi-instancia de SSE con pub/sub distribuido (se documenta como evolución futura mediante PostgreSQL `LISTEN/NOTIFY` o Redis).

## Decisions

### 1. Modelo de datos de Reservas (`reservations` y `reservation_passengers`)
- **Decisión:** Crear dos tablas normalizadas mediante migración Alembic:
  - `reservations`: `id`, `code` (único, ej. `BY-XXXXXX`, `String(20)`), `user_id` (`FK users.id`), `trip_id` (`FK trips.id`), `cooperativa_id` (`FK cooperatives.id`, desnormalizado del turno para consultas rápidas futuras de ventanilla), `status` (`RESERVADA`, `CONFIRMADA`, `CANCELADA`, `EXPIRADA`), `holder_email` (`String(255)`), `holder_phone` (`String(10)`), `seat_count` (`Integer`, `1..6`), `total_amount` (`Numeric(8, 2)`), `payment_closes_at` (`DateTime(timezone=True)`), `expired_at` (`DateTime(timezone=True)`, nullable), `created_at`, `updated_at`.
  - `reservation_passengers`: `id`, `reservation_id` (`FK reservations.id`, `CASCADE`), `trip_seat_id` (`FK trip_seats.id`, `RESTRICT`), `seat_number` (`Integer`), `is_holder` (`Boolean`), `first_name` (`String(50)`), `last_name` (`String(50)`), `document_type` (`CEDULA` / `PASAPORTE`), `document_number` (`String(50)`), `fare_source` (`REGULAR`, `NATIONAL`, `COOPERATIVA`), `national_fare_id` (`FK national_fares.id`, nullable, `SET NULL`), `cooperativa_fare_id` (`FK cooperativa_fares.id`, nullable, `SET NULL`), `fare_name` (`String(100)`), `discount_percentage` (`Numeric(5, 2)`), `requires_verification` (`Boolean`), `fare_conditions` (`String(200)`, nullable), `base_price` (`Numeric(6, 2)`), `final_price` (`Numeric(6, 2)`).
  - Constraints clave: `UniqueConstraint(reservation_id, trip_seat_id)`, `UniqueConstraint(reservation_id, document_type, document_number)`, `CheckConstraint(seat_count >= 1 AND seat_count <= 6)`.
- **Alternativas consideradas:** Guardar ocupantes como JSONB en `reservations`. Descartado porque impide integridad referencial con `trip_seats`, `cooperativa_fares` (necesaria para `CA-126`) y consultas/validaciones de ventanilla futuras.

### 2. Concurrencia atómica sin bloqueo previo (`SELECT ... FOR UPDATE`)
- **Decisión:** Al recibir `POST /api/v1/reservas`, dentro de una única transacción de base de datos:
  1. Expirar reservas vencidas del turno (`expire_overdue_reservations(trip_id=...)`).
  2. Consultar y bloquear las filas de `TripSeat` solicitadas ordenadas por `seat_number ASC` con `.with_for_update()` (en PostgreSQL adquiere bloqueo exclusivo de fila; en SQLite la serialización de escritura de la transacción mantiene consistencia para pruebas).
  3. Validar que existan todos los asientos, que el turno esté en estado efectivo `PROGRAMADO`, con bus asignado, ruta y cooperativa activas, precio configurado y `can_sell_online = true`, y que cada `TripSeat.status == DISPONIBLE`.
  4. Si algún asiento no está `DISPONIBLE`, hacer rollback y responder `409 Conflict` con `{ "detail": "...", "conflicting_seats": [seat_numbers...] }`.
  5. Insertar `Reservation` + `ReservationPassenger`s, actualizar `TripSeat.status = RESERVADO`, crear notificación in-app y hacer commit.
  6. Después del commit, publicar evento SSE del turno.
- **Alternativas consideradas:** Holds temporales en base de datos o cola virtual externa. Descartadas por mala UX ante abandono de pestañas y complejidad/dependencias innecesarias.

### 3. Rate Limiting por usuario en memoria (`core/rate_limiter.py`)
- **Decisión:** Implementar un limitador ligero de ventana deslizante en memoria (por `user_id`, configurable vía `settings`, por defecto ej. `5` solicitudes por `60` segundos en creación de reservas, con soporte de reset en tests y bypass configurable por entorno si se requiere). Responde HTTP `429 Too Many Requests` con cabecera `Retry-After` y mensaje amigable.
- **Alternativas consideradas:** Agregar `slowapi` o Redis. Descartado por regla de no introducir dependencias innecesarias cuando una ventana deslizante thread-safe en Python cumple el requisito.

### 4. Actualización en tiempo real del croquis mediante SSE (`core/seat_events.py`)
- **Decisión:** Implementar un broker pub/sub en memoria por `trip_id` (`SeatEventBroker`) usando `asyncio.Queue` por suscriptor y exponer `GET /api/v1/catalogo/turnos/{trip_id}/asientos/stream` con `StreamingResponse(..., media_type="text/event-stream")`.
  - Cuando `ReservationService` confirma una reserva o expira una reserva vencida, notifica al broker con el resumen de cambios (`trip_id`, `updated_seats: [{seat_number, status}]`, contadores o señal de recarga) tras el commit.
  - Incluye keep-alive periódico (`: ping\n\n`) y limpieza automática al desconectarse el cliente.
  - En frontend, `useSeatMapStream.ts` usa `EventSource` nativo, aplica los cambios directamente al `seatMap` reactivo, retira de `selectedSeatNumbers` cualquier asiento que deje de estar `DISPONIBLE` mostrando un aviso al usuario, y cierra la conexión al salir del paso 2 o cambiar de turno.
- **Alternativas consideradas:** WebSockets (bidireccionalidad innecesaria para actualizaciones solo servidor→cliente) o polling fijo (mayor latencia y tráfico innecesario).

### 5. Cálculo de tarifas por ocupante y endpoints de catálogo/reservas
- **Decisión:**
  - Exponer `GET /api/v1/catalogo/turnos/{trip_id}/tarifas` (público de solo lectura) retornando la tarifa efectiva del turno, las `NationalFare` (`50%`, `requires_verification = true`) y las `CooperativaFare` activas con `adjustment_type = DESCUENTO` de la cooperativa del turno.
  - En backend (`core/reservations.py`), calcular `raw = effective_price * (100 - discount_pct) / 100` y aplicar `round_up_to_step(raw)` de `core/pricing.py` (múltiplo superior de `$0.05`). Si `discount_pct == 100`, resultado `$0.00`. Nunca sumar `TerminalFee`.
  - Exponer `POST /api/v1/reservas`, `GET /api/v1/reservas/mias` y `GET /api/v1/reservas/{reservation_id}` protegidos con `Depends(require_role("PASAJERO"))` y verificación de propiedad (`reservation.user_id == current_user.id`).

### 6. Liberación automática de reservas vencidas (idempotente)
- **Decisión:** Implementar `ReservationService.expire_overdue_reservations(trip_id: Optional[int] = None, now: Optional[datetime] = None) -> int`:
  - Busca reservas con `status == RESERVADA` y `payment_closes_at <= now` (filtrando por `trip_id` cuando se invoca bajo demanda).
  - Bloquea filas y transiciona `RESERVADA → EXPIRADA`, registra `expired_at = now`, devuelve los `TripSeat` asociados que sigan en `RESERVADO` a `DISPONIBLE`, crea notificación in-app al pasajero y, tras el commit, publica eventos SSE para cada `trip_id` afectado.
  - Se invoca en:
    1. Bucle periódico en `main.py` (`lifespan`, cada `60` segundos configurable vía `settings.RESERVATION_EXPIRATION_INTERVAL_SECONDS`).
    2. Bajo demanda antes de `get_public_trip_seat_map`, `create_reservation` y `list_my_reservations`, garantizando consistencia inmediata incluso entre ticks del bucle.

### 7. Arquitectura Frontend (Vue 3 + Pinia + shadcn-vue)
- **Decisión:**
  - Extender `stores/reservas.store.ts` para gestionar `selectedSeatNumbers` (máx. 6), `bookingStep` (`1 | 2 | 3`), `tripFares`, `lastCreatedReservation` (comprobante inmediato) y `myReservations` (`Historial`).
  - Separar responsabilidades en componentes enfocados siguiendo `AGENTS.md`:
    - `TripSeatMapStep.vue`: añade interacción de clic sobre asientos `DISPONIBLE`, estado visual `Seleccionado` (`bg-primary text-primary-foreground`), panel lateral de resumen con aviso de no bloqueo y suscripción SSE (`useSeatMapStream.ts`).
    - `OccupantsConfirmStep.vue`: encabezado del turno, formularios dinámicos de titular (con botón "Usar datos de mi perfil" y teléfono obligatorio) y acompañantes (`CEDULA`/`PASAPORTE`), selector de tarifa con alertas documentales, resumen final con desglose, aviso de exclusión de tasas de terminal y acción "Registrar reserva".
    - `ReservationReceiptCard.vue`: comprobante digital post-reserva con estado `RESERVADA`, código, plazo límite y botones "Ver croquis actualizado" e "Ir a Mis reservas".
    - `ReservationHistoryTab.vue`: reemplaza el placeholder de la pestaña `Historial` mostrando tarjetas de reservas con filtro por estado (`Todas`, `Reservadas`, `Confirmadas`, `Expiradas`, `Canceladas`) en modo consulta.

## Risks / Trade-offs

- **[SSE en múltiples workers/instancias]** → En despliegues con más de un proceso FastAPI, el broker en memoria solo notifica clientes conectados al mismo proceso. *Mitigación:* el proyecto opera en instancia única; se encapsula `SeatEventBroker` detrás de una interfaz simple para migrar fácilmente a PostgreSQL `LISTEN/NOTIFY` o Redis si escala horizontalmente, y el endpoint `POST /api/v1/reservas` siempre valida en BD y refresca el croquis en `409`.
- **[Rate limiting en memoria]** → Reinicios del servidor limpian contadores y no se comparten entre réplicas. *Mitigación:* suficiente para protección por instancia; encapsulado en `core/rate_limiter.py` con interfaz reemplazable.
- **[Compatibilidad SQLite vs PostgreSQL en `FOR UPDATE`]** → SQLite ignora la cláusula `FOR UPDATE`. *Mitigación:* SQLAlchemy emite `FOR UPDATE` en PostgreSQL y lo omite limpiamente en SQLite; además se añaden pruebas específicas de concurrencia/conflictos sobre la capa de servicio y repositorio.
- **[Desincronización si SSE se desconecta en red inestable]** → El cliente podría no recibir un evento temporalmente. *Mitigación:* reconexión automática nativa de `EventSource` con recarga del snapshot `GET /asientos` al reconectar y validación atómica `409` al confirmar.

## Migration Plan

1. Generar migración Alembic para crear tablas `reservations` y `reservation_passengers` con todos sus constraints e índices (`ix_reservations_user_created`, `ix_reservations_status_payment_closes`, `ix_reservation_passengers_trip_seat`).
2. Aplicar `alembic upgrade head` (operación estrictamente aditiva; no modifica tablas existentes).
3. Desplegar backend con el nuevo `reservas_router`, endpoint SSE y bucle periódico de expiración de reservas habilitado por configuración (`RESERVATION_EXPIRATION_ENABLED=true`).
4. Desplegar frontend con paso 2 interactivo, paso 3 de ocupantes, comprobante y pestaña `Historial`.
5. **Rollback:** revertir despliegue de frontend/backend y ejecutar `alembic downgrade -1` si fuera necesario (las tablas nuevas no alteran el esquema previo).
