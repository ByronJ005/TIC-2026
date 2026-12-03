# Proposal

## Why

Tras revisar las reglas de negocio reales del transporte interprovincial ecuatoriano y la operación diaria de los administradores del terminal y de cooperativas en BoletoYa, se identificaron tres ajustes necesarios sobre los submódulos ya implementados de Rutas (05), Precios y Tarifas (06) y Buses y Asientos (07): eliminar ajustes masivos negativos poco realistas incorporando un mecanismo seguro de reversión, alinear la capacidad y distribución de asientos de buses con la flota real en Ecuador, y automatizar la creación de la ruta de retorno para agilizar el registro de rutas.

## What Changes

- **Precios y Tarifas (`route-pricing`):**
  - **BREAKING (validación):** El ajuste porcentual masivo pasa de admitir `-50%` a `+200%` (distinto de `0%`) a admitir únicamente incrementos positivos entre **`1%` y `200%`** (hasta 2 decimales), tanto para `ADMIN_GENERAL` como para `ADMIN_COOPERATIVA`.
  - Se elimina el escenario de bloqueo inferior (`< $0.35`) en ajustes masivos; permanece únicamente el bloqueo por superar `$99.95`.
  - Se agrega la operación de **reversión (cancelación/rollback) del último ajuste porcentual masivo no revertido** por alcance (`GENERAL` o `COOPERATIVA`), con **vista previa parcial** que restaura a su precio anterior las rutas sin modificaciones posteriores y omite con aviso las rutas editadas después del ajuste.
  - Se amplía el historial inmutable de precios (`route_price_history`) con el tipo `REVERSION` y se extiende `price_adjustment_operations` para registrar el estado de reversión e impedir dobles reversiones, manteniendo auditoría y el enlace a `TripReservationGuard` + `NotificationService`.
- **Buses y Asientos (`bus-management`):**
  - **BREAKING (validación y constraint DB):** Se actualizan los rangos de capacidad y distribución por piso a los estándares ecuatorianos:
    - `ESTANDAR` (un piso): **`40` a `45`** asientos (antes `30` a `45`).
    - `DOBLE_PISO` (dos pisos): **`43` a `64`** asientos totales (antes `46` a `80`), con primer piso entre **`12` y `16`** asientos (antes `1` a `N-1`) y la diferencia asignada automáticamente al segundo piso (`27` a `52`).
- **Rutas Generales y de Cooperativa (`general-routes`, `cooperative-routes`):**
  - Al crear una ruta general o una ruta específica de cooperativa, se agrega una opción marcada por defecto (**"Crear también la ruta de retorno"**) que, dentro de la misma petición, crea automáticamente la ruta de retorno intercambiando Origen y Destino, regenerando el prefijo `Destino - Origen`, conservando distancia, tiempo estimado, sufijo del nombre (`name_suffix`) y descripción, e invirtiendo el orden secuencial de las paradas intermedias.
  - Si la ruta de retorno ya existe en el mismo alcance (mismo Origen, Destino y Distancia), se omite sin duplicar y se informa `"Ruta registrada. La ruta de retorno ya existía"`.
  - Si el administrador desmarca la opción, solo se registra la ruta ingresada. Tras crearse, ambas rutas son completamente independientes.

## Capabilities

### New Capabilities
<!-- Ninguna capacidad nueva independiente; todos los cambios refinan capacidades existentes. -->

### Modified Capabilities
- `route-pricing`: Restringir el ajuste porcentual masivo al rango positivo `1%`–`200%` (solo bloqueo por límite superior `> $99.95`) y agregar la reversión con vista previa parcial del último ajuste porcentual masivo no revertido por alcance (`GENERAL` y `COOPERATIVA`), con historial tipo `REVERSION`, auditoría y notificación vía `TripReservationGuard`.
- `bus-management`: Actualizar los rangos de capacidad y distribución por piso (`ESTANDAR`: `40–45`; `DOBLE_PISO`: `43–64` con primer piso `12–16` y la diferencia en el segundo piso) en creación individual, creación por lote y edición de estructura.
- `general-routes`: Incorporar la creación automática opcional (marcada por defecto) de la ruta de retorno en la misma petición con paradas intermedias invertidas, omisión sin duplicar si ya existe e independencia posterior.
- `cooperative-routes`: Incorporar el mismo flujo de creación automática de ruta de retorno (marcada por defecto, paradas invertidas, omisión sin duplicar dentro de la misma cooperativa e independencia posterior) al registrar rutas específicas en "Mis rutas".

## Impact

- **Base de datos (Alembic / PostgreSQL):**
  - Nueva migración para: (1) ampliar `ck_route_price_history_change_type` con `'REVERSION'` y agregar columnas de reversión en `price_adjustment_operations` (`reverted_at`, `reverted_by_user_id`, `revert_reason`, `revert_operation_id`); (2) actualizar `ck_buses_structure_valid` y `ck_bus_seats_seat_number_range` (máximo `64`) en `buses` y `bus_seats`.
- **Backend (FastAPI):**
  - Precios: `core/pricing.py`, `models/pricing.py`, `schemas/pricing_schemas.py`, `repositories/route_price_repository.py`, `services/route_pricing_service.py`, `api/v1/precios_generales_router.py`, `api/v1/precios_cooperativa_router.py`.
  - Buses: `core/buses.py`, `models/bus.py`, `schemas/bus_schemas.py`.
  - Rutas: `schemas/route_schemas.py`, `services/route_service.py`, `services/cooperativa_route_service.py`.
- **Frontend (Vue 3 + TypeScript + Pinia + shadcn-vue):**
  - Precios: `BulkAdjustmentDialog.vue`, nuevo diálogo de vista previa de reversión (`RollbackAdjustmentDialog.vue` o integrado), `PriceHistoryDialog.vue` (etiqueta `Reversión`), `PreciosGeneralesView.vue`, `PreciosTarifasCooperativaView.vue`, `precios.service.ts`, `precios.store.ts`, validadores de precios.
  - Buses: `bus-validators.ts`, `BusFormDialog.vue`, `BusBatchDialog.vue` (incluyendo cálculo visual del segundo piso).
  - Rutas: `RouteFormModal.vue` (o componente de formulario de rutas), `RutasGeneralesView.vue`, `RutasCooperativaView.vue`, `rutas.service.ts`, `rutas.store.ts`.
- **Pruebas:** Actualización de pruebas unitarias/integración backend (`pytest`) y frontend (`vitest`) para precios, buses y rutas, más nuevos tests para rollback masivo y creación automática de ruta de retorno.
