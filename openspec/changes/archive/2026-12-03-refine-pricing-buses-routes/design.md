# Design

## Context

Los submódulos de Rutas (05), Precios y Tarifas (06) y Buses y Asientos (07) ya se encuentran implementados siguiendo la arquitectura por capas de BoletoYa (`Router → Service → Repository → PostgreSQL` en FastAPI/SQLAlchemy y `View/Component → Store/Composable → Service → REST API` en Vue 3/Pinia/shadcn-vue). Ver [proposal.md](proposal.md) para la motivación y alcance.

Restricciones técnicas relevantes del estado actual:
- `route_price_history` tiene un `CheckConstraint` en PostgreSQL (`ck_route_price_history_change_type`) limitado a `('FIJO', 'PORCENTAJE')`.
- `price_adjustment_operations` registra cada ajuste masivo con `operation_id`, `scope` (`GENERAL` | `COOPERATIVA`) y `cooperativa_id`, pero aún no registra estado de reversión.
- `buses` y `bus_seats` poseen `CheckConstraint` en PostgreSQL (`ck_buses_structure_valid` con rangos `30–45` y `46–80`, y `ck_bus_seats_seat_number_range` hasta `80`).
- `RouteService.create_general_route` y `CooperativaRouteService.create_specific_route` validan unicidad por `(origin_id, destination_id, distance_km)` dentro de su alcance y persisten la ruta y sus `route_stops` ordenadas por `stop_order`.

## Goals / Non-Goals

**Goals:**
- Restringir el ajuste porcentual masivo a incrementos positivos (`1%`–`200%`) y habilitar una reversión segura, auditable e idempotente del último ajuste masivo no revertido por alcance (`GENERAL` / `COOPERATIVA`).
- Actualizar las reglas y constraints de capacidad/distribución de asientos de buses en base de datos, backend y frontend a la flota ecuatoriana (`40–45` estándar; `43–64` doble piso con `12–16` en el primer piso).
- Automatizar la creación de la ruta de retorno en la misma petición tanto para rutas generales como específicas, manteniendo independencia total tras su creación y sin duplicar rutas existentes.

**Non-Goals:**
- No se implementa reversión de ajustes masivos arbitrarios antiguos (solo el último ajuste masivo no revertido de cada alcance).
- No se crea un vínculo relacional ni sincronización posterior entre ruta de ida y ruta de retorno (edición, precios y desactivación permanecen independientes).
- No se modifican las reglas de tarifas de cooperativa (`DESCUENTO` 1–100%, `RECARGO` 1–200%), parámetros tarifarios nacionales ni la tasa informativa del terminal.

## Decisions

### 1. Ajuste masivo positivo (`1%`–`200%`) y eliminación del límite inferior en masivos
- **Decisión:** Actualizar en `backend/src/core/pricing.py` `ADJUSTMENT_PCT_MIN = Decimal("1.00")`, `ADJUSTMENT_PCT_MAX = Decimal("200.00")` y el mensaje `ERROR_ADJUSTMENT_PERCENTAGE_INVALID = "El porcentaje debe estar entre 1% y 200%"`. En `_evaluate_scope_routes`, mantener la validación de rango superior (`new_price > PRICE_MAX`).
- **Racional:** Todo precio vigente ya cumple `>= $0.35`; al restringir el porcentaje a `[1.00, 200.00]`, el precio calculado siempre es mayor que el actual y nunca puede bajar de `$0.35`.
- **Alternativa descartada:** Permitir `0.01%`–`200%`. Se descartó porque los requerimientos de negocio fijaron el mínimo explícito en `1%`, alineado con el mínimo de recargos en tarifas de cooperativa.

### 2. Reversión (Rollback) parcial con vista previa del último ajuste masivo
- **Decisión:**
  - **Modelo de datos:**
    - Ampliar `ck_route_price_history_change_type` a `('FIJO', 'PORCENTAJE', 'REVERSION')`.
    - Agregar en `price_adjustment_operations`: `reverted_at` (`DateTime(timezone=True)`, nullable), `reverted_by_user_id` (`Integer`, FK `users.id`, nullable), `revert_reason` (`String(150)`, nullable) y `revert_operation_id` (`String(64)`, unique, nullable).
  - **Criterio de operación reversible:** Por cada alcance (`scope='GENERAL'` o `scope='COOPERATIVA'` + `cooperativa_id`), se consulta la operación más reciente (`ORDER BY created_at DESC, id DESC LIMIT 1`). Solo es reversible si `reverted_at IS NULL`. Si la última operación ya fue revertida, no existe operación reversible (no se retrocede en cadena a operaciones más antiguas).
  - **Detección de rutas modificadas posteriormente (estrategia parcial):** Para cada `RoutePriceHistory` perteneciente a `op.operation_id`, se verifica el historial más reciente de esa ruta (`latest_history`) y su estado actual:
    - Si `latest_history.operation_id != op.operation_id` o `route.current_price != history.new_price`, la ruta se clasifica como **omitida** (`status="OMITIDA_MODIFICADA"`, motivo `"Modificada después del ajuste"`).
    - Si la ruta está inactiva o pertenece a una cooperativa desactivada, se clasifica como **omitida** (`OMITIDA_INACTIVA` / `OMITIDA_COOPERATIVA_INACTIVA`).
    - Si conserva exactamente el precio y es la última entrada de historial, se clasifica como **restaurable** (`status="RESTAURA"`, volviendo a `history.previous_price`).
  - **Endpoints REST** (simétricos bajo `/api/v1/precios-generales` y `/api/v1/precios-cooperativa`):
    - `GET /ajuste/ultimo-reversible` → devuelve metadatos del último ajuste masivo si está pendiente de reversión (o `has_reversible: false`).
    - `POST /ajuste/reversion/vista-previa` → genera `RollbackPreviewResponse` con filas `RESTAURA` y `OMITIDA_*`, `version` (hash SHA-256 del estado actual de las rutas y de la operación), `revert_operation_id` (UUID) y `can_confirm` (`restorable_count > 0`).
    - `POST /ajuste/reversion/confirmar` → bloquea las filas (`FOR UPDATE`), valida `version` e idempotencia (`revert_operation_id` y `reverted_at IS NULL`), actualiza `route.current_price`, inserta `RoutePriceHistory(change_type="REVERSION")`, marca `PriceAdjustmentOperation.reverted_at`, registra `AuditLog(action="REVERT_BULK_ADJUSTMENT")` e invoca `TripReservationGuard` + `NotificationService` sobre las rutas restauradas.
- **Alternativa descartada:** Bloquear todo el rollback si una sola ruta fue editada después (estrategia estricta). Se descartó porque en alcance `GENERAL` basta que una cooperativa edite una ruta específica suya para bloquear al Administrador General.

### 3. Rangos de asientos de buses ecuatorianos y migración de constraints
- **Decisión:**
  - En `backend/src/core/buses.py`: `ESTANDAR_MIN_SEATS = 40`, `ESTANDAR_MAX_SEATS = 45`, `DOBLE_PISO_MIN_SEATS = 43`, `DOBLE_PISO_MAX_SEATS = 64`, `DOBLE_PISO_FIRST_FLOOR_MIN = 12`, `DOBLE_PISO_FIRST_FLOOR_MAX = 16`.
  - En `backend/src/models/bus.py` y migración Alembic: actualizar `ck_buses_structure_valid` y reducir el tope de `ck_bus_seats_seat_number_range` de `80` a `64`.
  - En frontend (`bus-validators.ts`, `BusFormDialog.vue`, `BusBatchDialog.vue`): actualizar constantes, mensajes de validación, límites de inputs y mostrar en vivo el cálculo de asientos del segundo piso (`capacidad - primer_piso`).
- **Racional:** Como `43 - 16 = 27 >= 1`, el segundo piso siempre tiene al menos 27 asientos y nunca queda vacío; el solapamiento en `43–45` es intencional porque `bus_type` se selecciona explícitamente.

### 4. Creación síncrona de ruta de retorno opcional (marcada por defecto)
- **Decisión:**
  - Agregar `create_return_route: bool = True` a `RouteCreate`.
  - Extender `RouteDetailResponse` con campos opcionales retrocompatibles: `return_route_created: bool = False`, `return_route_skipped_existing: bool = False`, `return_route_id: Optional[int] = None` y `message: Optional[str] = None`.
  - Ejecutar la creación de la ruta principal y la de retorno **de forma síncrona dentro de la misma petición/transacción** en `RouteService.create_general_route` y `CooperativaRouteService.create_specific_route`:
    - Si `create_return_route=True`, se verifica unicidad del retorno `(destination_id, origin_id, distance_km)` en el mismo alcance (`cooperativa_id`).
    - Si ya existe: no se duplica, `return_route_skipped_existing = True`, `message = "Ruta registrada. La ruta de retorno ya existía"`.
    - Si no existe: se crea la ruta de retorno con `origin_id=data.destination_id`, `destination_id=data.origin_id`, `name=_resolve_route_name(dest.name, origin.name, data.name_suffix)`, mismos `name_suffix`, `distance_km`, `estimated_time_minutes`, `description`, `is_active=True`, paradas intermedias invertidas (`stop_order` renumerado `1..k` en orden inverso) y su registro de auditoría independiente.
  - En frontend: agregar el checkbox **"Crear también la ruta de retorno"** marcado por defecto solo en modo creación (no en edición) y mostrar el `message` devuelto por el backend en el toast.
- **Alternativa descartada:** Usar `BackgroundTasks` (asíncrono). Se descartó porque causaría condiciones de carrera al recargar el listado en el frontend e impediría informar al instante cuando la ruta de retorno ya existía.

## Risks / Trade-offs

- **[Migración Alembic con datos de prueba previos en `buses`]** → Si la base de datos local contiene buses creados anteriormente con `ESTANDAR` de 30–39 asientos o `DOBLE_PISO` fuera de `43–64` / primer piso fuera de `12–16`, `ALTER TABLE buses ADD CONSTRAINT ck_buses_structure_valid` fallará. Mitigación: documentar la verificación previa y, si existen filas de prueba incompatibles en entorno dev, ajustarlas o limpiarlas antes de aplicar el constraint (o validar en la migración).
- **[Reversión cuando el último ajuste masivo afectó 0 rutas restaurables]** → Si todas las rutas afectadas por el último ajuste masivo fueron editadas manualmente después, `restorable_count == 0` y `can_confirm = False`. Mitigación: mostrar claramente en la vista previa que todas las rutas fueron modificadas posteriormente y deshabilitar la confirmación.
- **[Compatibilidad con tests existentes]** → Múltiples pruebas unitarias actuales usan porcentajes negativos (`-10%`, `-50%`), buses de `30`, `50` (con primer piso `20`) u `80` asientos, y esperan exactamente 1 ruta al crear una ruta. Mitigación: actualizar sistemáticamente fixtures y aserciones en las suites de `pytest` y `vitest` como parte de las tareas.

## Migration Plan

1. Generar una migración Alembic única con dos bloques bien definidos:
   - **Precios:** ampliar `ck_route_price_history_change_type` para incluir `'REVERSION'`; agregar columnas `reverted_at`, `reverted_by_user_id`, `revert_reason`, `revert_operation_id` (con índice único parcial/nullable) en `price_adjustment_operations`.
   - **Buses:** reemplazar `ck_buses_structure_valid` en `buses` y `ck_bus_seats_seat_number_range` en `bus_seats` por los nuevos rangos (`40–45`, `43–64`, primer piso `12–16`, `seat_number <= 64`).
2. Implementar `downgrade()` revirtiendo los constraints y eliminando las columnas de reversión en `price_adjustment_operations`.
3. Ejecutar `alembic upgrade head` y correr la suite completa de `pytest` y `npm run test:unit` + `npm run lint`.
