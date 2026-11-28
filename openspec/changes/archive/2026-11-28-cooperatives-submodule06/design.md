# Design

## Context

Ver `proposal.md` (Why / What Changes) y las specs `route-pricing`, `terminal-fare-parameters`, `cooperative-fares` y el delta de `module-access-by-role`. Estado actual: capas `api/v1` → `services` → `repositories`; `routes` unificada (`cooperativa_id NULL` = general) en `models/route.py` sin precio; `cooperativa_general_routes` para adopciones; `core/permissions.py` con `require_role`, `require_own_cooperativa` y `require_active_cooperativa` (que bloquea también las lecturas con 403 `COOPERATIVA_ASIGNADA_INACTIVA`); `AuditService.record(user_id, action, module, entity, entity_id, result, details)` con `result="SUCCESS"` por defecto; `schemas/validators.py` para validaciones reutilizables. En el frontend, `router/index.ts` declara `precios-generales` (ADMIN_GENERAL) y `tarifas` (ADMIN_COOPERATIVA) con `ModulePlaceholderView`, y `DashboardLayout.vue` define la etiqueta "Tarifas específicas". Todo el dinero se maneja con `Numeric` en BD y `Decimal` en Python.

## Goals / Non-Goals

**Goals:**
- Entregar RF-15 y RF-16 respetando Router → Service → Repository y Component → Store/Composable → API Service.
- Garantizar en backend y PostgreSQL las invariantes de precio (rango, múltiplo de `$0.05`), la atomicidad del ajuste masivo, la vigencia de la vista previa, la idempotencia y el aislamiento por cooperativa.
- Reutilizar una única lógica de precios para el alcance general y el de cooperativa.

**Non-Goals:**
- Gráfico spline, edición de parámetros nacionales o de la tasa del terminal, cálculo del boleto, verificación de pasajeros y mensajes de ventanilla/impuestos en la UI (solo se dejan documentados los enlaces con `TripReservationGuard` y recordatorios para Reservas).
- Una librería nueva de UI o de gráficos.

## Decisions

1. **Precio vigente en `routes.current_price` + historial append-only.** `NUMERIC(5,2) NULL` (`NULL` = "Sin precio") con `CHECK` de rango `0.35 – 99.95` y múltiplo exacto de `0.05`. Alternativa: tabla de precios vigentes separada; descartada porque buses, turnos y reservas ya referencian `routes` y un solo `JOIN` basta. El historial (`route_price_history`) nunca se actualiza ni borra; `previous_price NULL` indica precio inicial. `change_type` es `FIJO` o `PORCENTAJE`; `operation_id` enlaza las filas de un ajuste masivo.

2. **Aritmética monetaria centralizada.** Módulo `core/pricing.py` con `PRICE_MIN=Decimal("0.35")`, `PRICE_MAX=Decimal("99.95")`, `PRICE_STEP=Decimal("0.05")`, `validate_price(value)` y `round_up_to_step(value)` = `(value / STEP).to_integral_value(ROUND_CEILING) * STEP` cuantizado a dos decimales. Nunca `float`. El frontend replica la regla con enteros en centavos para evitar errores de coma flotante (`Math.ceil(scaled / 50000) * 5`).

3. **Un solo servicio para ambos alcances.** `RoutePricingService` recibe un `PricingScope` (`GENERAL` o `COOPERATIVA` con `cooperativa_id` tomado de `current_user`, nunca de la solicitud). En **precio fijo individual**, `GENERAL` permite solo rutas con `cooperativa_id IS NULL` y `COOPERATIVA` solo `cooperativa_id = :user_coop` (rutas generales adoptadas o ajenas responden 403). En **ajuste porcentual masivo**, `GENERAL` evalúa **todas las rutas del terminal** (generales + específicas de cooperativas activas, omitiendo las específicas cuya cooperativa tenga `is_active = false`), mientras que `COOPERATIVA` evalúa únicamente `cooperativa_id = :user_coop`.

4. **Ajuste masivo en dos pasos con versión e idempotencia.**
   - `POST .../ajuste/vista-previa` `{percentage}` calcula en memoria sin escribir, devuelve filas (`route_id`, `scope_label` = `"General"` o nombre de la cooperativa, `cooperativa_name`, `current_price`, `calculated_price`, `new_price`, `status` ∈ `CAMBIA | SIN_CAMBIO | FUERA_DE_RANGO`), las rutas omitidas (`SIN_PRECIO`, `INACTIVA` o `COOPERATIVA_INACTIVA` con su contador `omitted_inactive_cooperativa_count`), `can_confirm`, un `operation_id` (UUID generado por el servidor) y `version` (SHA-256 de `percentage` + lista ordenada de `(route_id, is_active, coop_is_active, current_price)` del conjunto evaluado).
   - `POST .../ajuste/confirmar` `{percentage, operation_id, version}`: en una transacción bloquea las rutas del alcance (`SELECT ... FOR UPDATE ORDER BY id` usando `selectinload` para evitar `OUTER JOIN` con `FOR UPDATE` en PostgreSQL), recalcula la versión y, si difiere, devuelve 409 "vista previa desactualizada"; si alguna fila queda fuera de rango, 422 sin escribir; inserta primero `price_adjustment_operations` (`UNIQUE(operation_id)`) para que un reintento falle con 409 por conflicto de unicidad, actualiza `current_price` y crea el historial solo de filas con cambio. Si ninguna fila cambia, no inserta nada y responde 200 con `applied_count=0`.
   - Alternativa: confirmar en un solo paso recalculando; descartada porque el usuario debe ver exactamente lo que se aplicará (RN-15.5).

5. **Precio fijo con bloqueo de fila.** `PUT .../rutas/{route_id}/precio` `{price, reason?}` carga la ruta con `FOR UPDATE`, verifica alcance, valida con `validate_price`, conserva intacto el estado `is_active` (permite inactivas sin reactivarlas, RN-15.3), actualiza y registra el historial en la misma transacción. Si el precio es igual al actual responde 200 sin historial duplicado.

6. **Solo lectura con cooperativa desactivada.** Se añade la dependencia `require_cooperativa_member` (rol + `cooperativa_id` asignado, sin exigir actividad) para los `GET`; las escrituras siguen usando `require_active_cooperativa` (403 con `code=COOPERATIVA_ASIGNADA_INACTIVA`). `GET /precios-cooperativa/contexto` devuelve `cooperativa_is_active`; la vista, si es falso, oculta todas las secciones de gestión y muestra únicamente "Cooperativa desactivada" (patrón visual de Submódulo 05, CA-121).

7. **Parámetros nacionales y tasa como tablas sembradas de solo lectura.** `national_fares` y `terminal_fees` se crean y se siembran en la migración con `code` estable (`TERCERA_EDAD`, `DISCAPACIDAD`, `ESTUDIANTE`, `MENOR_EDAD`; `INGRESO_GENERAL`, `INGRESO_EXONERADO`) y `legal_basis` (texto y URL de RN-15.7). Solo existe `GET /parametros-tarifarios` (`require_role("ADMIN_GENERAL","ADMIN_COOPERATIVA")`), sin otros métodos; los cambios futuros son una migración de datos.

8. **Tarifas de cooperativa.** `cooperativa_fares` con `adjustment_type` (`DESCUENTO`/`RECARGO`), `percentage NUMERIC(5,2)` y `CHECK` de rango por tipo. El nombre se normaliza en el servicio (recorte y colapso de espacios) y la unicidad se garantiza con índice único `(cooperativa_id, lower(name))`; el servicio verifica antes y traduce la violación del índice a 409 (carreras). Sin `DELETE`; `PATCH .../estado` alterna `is_active`; reactivar y editar reutilizan las mismas validaciones. La respuesta incluye `signed_percentage` y `formatted_percentage` (ej. `-15%` / `+25%`).

9. **Auditoría ampliada y con intentos rechazados.** Migración que agrega a `audit_logs` columnas nulas `user_role`, `cooperativa_id`, `operation_id`, `old_value`, `new_value` y `reason`. `AuditService.record` mantiene compatibilidad y recibe un objeto opcional `AuditContext`. Resultados almacenados: `SUCCESS`, `REJECTED` y `ERROR`. Para que un intento rechazado persista aunque la transacción principal se revierta, `record_after_rollback` hace `rollback()` y confirma la auditoría en una sesión independiente; además `AuditedPricingRoute` registra los rechazos de validación Pydantic en peticiones de escritura.

10. **Permisos y pertenencia (`permissions.py`).** Los endpoints usan `require_role(...)` y las dependencias centralizadas; la cooperativa sale de `current_user.cooperativa_id`. Un recurso existente de otra cooperativa responde 403 (no 404), consistente con RN-13.1.

11. **Endpoints (todos bajo `/api/v1`).**
    - `ADMIN_GENERAL`: `GET /precios-generales/rutas`, `PUT /precios-generales/rutas/{id}/precio`, `POST /precios-generales/ajuste/vista-previa`, `POST /precios-generales/ajuste/confirmar`, `GET /precios-generales/rutas/{id}/historial`, `GET /precios-generales/especificas` y `GET /precios-generales/especificas/{id}/historial`.
    - `ADMIN_COOPERATIVA`: `GET /precios-cooperativa/contexto`, `GET /precios-cooperativa/generales`, `GET /precios-cooperativa/generales/{id}/historial`, `GET /precios-cooperativa/rutas`, `GET /precios-cooperativa/rutas/{id}/historial`, `PUT /precios-cooperativa/rutas/{id}/precio`, `POST /precios-cooperativa/ajuste/vista-previa` y `POST /precios-cooperativa/ajuste/confirmar`.
    - `ADMIN_COOPERATIVA`: `GET|POST /tarifas-cooperativa`, `PUT /tarifas-cooperativa/{id}`, `PATCH /tarifas-cooperativa/{id}/estado`.
    - Ambos roles: `GET /parametros-tarifarios`.
    - `RouteResponse` incorpora `current_price` (nullable).

12. **Frontend.** `PreciosGeneralesView.vue` y `PreciosTarifasCooperativaView.vue` (pestañas "Precios de rutas" y "Tarifas"; cooperativa desactivada → solo el mensaje). Componentes en `components/precios/` (`PriceFixedDialog`, `BulkAdjustmentDialog` con badge de alcance `General`/cooperativa y contador de cooperativas desactivadas omitidas, `PriceHistoryDialog`, `RoutePriceTable`, `TerminalParametersCard`) y `components/tarifas/` (`CooperativaFareFormDialog`, `CooperativaFareTable`). Lógica en composables `usePriceForm`, `useBulkAdjustment`, `useRoutePrices`, `useCooperativaFares`; HTTP solo en `precios.service.ts`, `tarifas.service.ts` y `parametros.service.ts`; stores `precios.store.ts` y `tarifas.store.ts`. Iconos `@lucide/vue`, tokens Soft Pop y compatibilidad claro/oscuro, sin emojis ni colores fijos.

13. **Enlace con Reservas para notificaciones (`TripReservationGuard` + `NotificationService`).** Siguiendo el patrón de Submódulo 05, se amplía `TripReservationGuard` (`src/services/trip_guard.py`) con `get_affected_passengers_for_routes(route_ids: List[int]) -> List[int]` y `get_affected_passengers_for_fare(fare_id: int) -> List[int]`, retornando únicamente IDs únicos de pasajeros con reservas futuras en estado `RESERVADO` o `CONFIRMADO` (excluyendo `CANCELADO`, `EXPIRADO`, viajes realizados y usuarios sin reservas). `NoopTripReservationGuard` retorna `[]`. Tras confirmar la transacción (`COMMIT`), `RoutePricingService.set_fixed_price`, `RoutePricingService.confirm_adjustment` (con los IDs de `changed_rows`) y `CooperativaFareService.update_fare_status(is_active=False)` consultan al guard e invocan `NotificationService.notify_users(...)` solo cuando existan pasajeros afectados (nunca a `ADMIN_COOPERATIVA`). Los fallos de correo siguen siendo tolerados sin revertir la operación. Adicionalmente queda documentado para el módulo de Reservas el recordatorio en ventanilla para tarifas con `requires_verification = true` y tarifas preferenciales nacionales.

## Risks / Trade-offs

- [Redondeo por coma flotante] → `Decimal` en backend, unidades enteras en frontend y pruebas con casos límite (`1.848`, `1.904`, `0.35`, `99.95`).
- [Dos administradores ajustan a la vez] → bloqueo `FOR UPDATE ORDER BY id`, versión SHA-256 de vista previa y `UNIQUE(operation_id)`.
- [Lecturas permitidas con cooperativa desactivada difieren de Submódulo 05] → dependencia `require_cooperativa_member` separada y documentada; la interfaz muestra únicamente el mensaje.
- [Mapeo de resultados de auditoría `SUCCESS`/`REJECTED`/`ERROR`] → códigos estables coherentes con los submódulos previos.
- [Parámetros normativos futuros] → tablas con `legal_basis`; actualización por migración técnica controlada.
- [Rutas existentes sin precio tras migrar] → `current_price NULL` es un estado válido ("Sin precio").

## Migration Plan

1. Migración Alembic `d6b1e5f2a3c4` encadenada a `c5a9d3e4f1b2`: agregar `routes.current_price` con su `CHECK`; crear `route_price_history`, `price_adjustment_operations`, `national_fares`, `terminal_fees`, `cooperativa_fares`; ampliar `audit_logs`; sembrar parámetros nacionales y tasa. Reversible (`downgrade` en orden inverso).
2. Sin variables de entorno nuevas ni dependencias nuevas.
3. Rollback: `alembic downgrade -1` y retirar los routers; los datos de Submódulos 04 y 05 no se ven afectados.
