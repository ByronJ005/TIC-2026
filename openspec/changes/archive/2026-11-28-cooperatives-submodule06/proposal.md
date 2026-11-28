# Proposal

## Why

Los Submódulos 04 y 05 dejaron registradas las cooperativas y las rutas (generales y específicas), pero ninguna ruta tiene precio y las opciones "Precios generales" (`/dashboard/precios-generales`) y "Tarifas específicas" (`/dashboard/tarifas`) siguen siendo placeholders (`ModulePlaceholderView`). Sin precios vigentes ni tarifas no se pueden construir turnos ni reservas con valor de boleto. Además, los precios deben ser trazables (historial), seguros ante concurrencia y comercialmente utilizables en boletería (múltiplos de `$0.05`). El Submódulo 06 (`submodule06.md`) cubre:

1. **RF-15**: precios de rutas generales por el `ADMIN_GENERAL` (precio fijo individual y ajuste porcentual masivo con vista previa), historial por ruta, supervisión de solo lectura de precios de rutas específicas y consulta informativa de tarifas nacionales y tasa del terminal.
2. **RF-16**: precios de rutas específicas por el `ADMIN_COOPERATIVA` (mismas reglas), consulta de precios de rutas generales adoptadas y gestión del catálogo de tarifas propias de la cooperativa (descuentos y recargos porcentuales).

## What Changes

- **Base de datos (migración Alembic)**
  - `routes.current_price NUMERIC(5,2) NULL`: precio vigente (`NULL` = "Sin precio"). `CHECK` de rango `0.35 – 99.95` y múltiplo de `0.05`.
  - `route_price_history(id, route_id, previous_price NULL, new_price, change_type [FIJO|PORCENTAJE], percentage NULL, reason NULL, operation_id NULL, changed_by_user_id, created_at)` con índice `(route_id, created_at DESC)`.
  - `price_adjustment_operations(id, operation_id UNIQUE, scope [GENERAL|COOPERATIVA], cooperativa_id NULL, percentage, affected_routes, reason NULL, created_by_user_id, created_at)`: evento global del ajuste masivo con efectos reales e identificador de idempotencia.
  - `national_fares(id, code UNIQUE, name, discount_percentage, legal_basis, legal_url, secondary_legal_url, display_order)` con semilla del 50% para Tercera Edad, Persona con Discapacidad, Estudiantes y Menores de Edad (filas independientes).
  - `terminal_fees(id, code UNIQUE, name, passenger_group, amount, legal_basis, legal_url, notes, display_order)` con semilla `$0.10` (general) y `$0.05` (exonerados 50%).
  - `cooperativa_fares(id, cooperativa_id, name, adjustment_type [DESCUENTO|RECARGO], percentage NUMERIC(5,2), requires_verification, conditions NULL, is_active, created_at, updated_at)` con índice único `(cooperativa_id, lower(name))` y `CHECK` de rango por tipo.
  - Ampliación de `audit_logs` con columnas opcionales (rol, cooperativa, identificador de operación, valor anterior, valor nuevo y motivo) para los requisitos de RN-15.9 y RN-16.6.
- **Precios de rutas (RF-15 y RF-16)**
  - Precio fijo individual: mayor a `$0.30` (mínimo `$0.35`), máximo `$99.95`, múltiplo exacto de `$0.05`, motivo opcional (máx. 150). Es la única forma de asignar el precio inicial. Editable también en rutas inactivas sin reactivarlas. Para `ADMIN_GENERAL` aplica exclusivamente a rutas generales (supervisa las específicas en solo lectura).
  - Ajuste porcentual masivo (`-50%` a `+200%`, distinto de `0%`):
    - Ejecutado por `ADMIN_GENERAL`: aplica a **todas las rutas activas con precio vigente del terminal** (generales y específicas de cooperativas activas), omitiendo rutas sin precio, inactivas o pertenecientes a cooperativas desactivadas. La vista previa identifica cada fila con su alcance (`General` o nombre de cooperativa).
    - Ejecutado por `ADMIN_COOPERATIVA`: afecta exclusivamente a sus propias rutas específicas activas con precio vigente.
    - En ambos casos usa vista previa de solo lectura (`Ruta | Precio Actual | Calculado (±X%) | Precio Nuevo`), redondeo comercial siempre hacia arriba a `$0.05` (aritmética `Decimal`), filas fuera de rango marcadas en error con confirmación bloqueada (frontend y backend) y filas "Sin cambio" sin historial.
  - Confirmación con versión de la vista previa (precios y conjunto de rutas) para rechazar datos obsoletos, e identificador único de operación para impedir reintentos duplicados. Todo en una única transacción (precio vigente + historial + evento global).
  - Historial por ruta ("Ver historial"): modal de solo lectura, del más reciente al más antiguo.
  - **ADMIN_GENERAL**: gestiona precios fijos de rutas generales, aplica ajuste porcentual masivo a todo el terminal (omitiendo cooperativas desactivadas) y ve debajo, agrupados por cooperativa en solo lectura, los precios de rutas específicas (con historial). **ADMIN_COOPERATIVA**: gestiona precios de "Mis rutas" y ve en solo lectura precio e historial de las rutas generales adoptadas.
- **Notificaciones a pasajeros con reservas futuras (enlace documentado)**: se extiende `TripReservationGuard` (patrón de Submódulo 05) + `NotificationService` (in-app y correo) para notificar tras confirmar: (a) cambio de precio fijo de una ruta → pasajeros con reservas futuras vigentes (`RESERVADO`/`CONFIRMADO`) en esa ruta; (b) ajuste porcentual masivo con cambios efectivos → pasajeros con al menos una reserva futura vigente en cualquiera de las rutas que cambiaron; (c) desactivación de tarifa propia de cooperativa → pasajeros con reservas futuras vigentes asociadas a esa tarifa (sin cancelar reservas). Nunca se notifica a usuarios sin reservas, con reservas `CANCELADO`/`EXPIRADO`, viajes realizados ni `ADMIN_COOPERATIVA`. La implementación actual `Noop` devuelve lista vacía y se prueba con guard simulado.
- **Recordatorio para Reservas (sin UI en Submódulo 06)**: queda documentado que el futuro módulo de Reservas deberá indicar al pasajero que presente documentación en ventanilla al seleccionar tarifas con `requires_verification = true` o tarifas preferenciales nacionales del 50%.
- **Parámetros nacionales y del terminal (solo lectura para todos los roles)**: tarifas preferenciales del 50% y tasa de ingreso al andén (`$0.10` / `$0.05`) con su base normativa. Sin endpoints de escritura; se actualizan por modificación técnica controlada (migración/seed). La tasa no se suma al precio de reservas; el mensaje al pasajero queda para el futuro submódulo de Reservas.
- **Tarifas propias de cooperativa (RF-16)**: crear, editar y activar/desactivar (baja lógica, sin borrado físico). Nombre (máx. 80, único por cooperativa sin distinguir mayúsculas, el nombre inactivo sigue reservado), tipo `DESCUENTO` (1–100%) o `RECARGO` (1–200%) con signo aplicado automáticamente, requiere verificación, condiciones opcionales (máx. 200) y estado.
- **Permisos y cooperativa desactivada**: pertenencia validada siempre con `current_user.cooperativa_id`; recursos de otra cooperativa → 403. Con cooperativa desactivada, la interfaz muestra únicamente el mensaje "Cooperativa desactivada" y el backend permite solo lectura (escrituras → 403).
- **Auditoría**: módulo `PRECIOS_TARIFAS`; se registran operaciones exitosas, rechazadas y fallidas con valores anterior y nuevo; los ajustes masivos comparten identificador de operación y no dejan registros parciales.
- **Sidebar**: el ítem de `ADMIN_COOPERATIVA` pasa de "Tarifas específicas" a **"Precios y tarifas específicas"** (`DashboardLayout.vue`, `router/index.ts`, spec `module-access-by-role`).
- **Frontend**
  - `PreciosGeneralesView.vue` (reemplaza el placeholder `precios-generales`) y `PreciosTarifasCooperativaView.vue` (reemplaza el placeholder `tarifas`, con pestañas "Precios de rutas" y "Tarifas"). Componentes compartidos para precio fijo, vista previa del ajuste masivo (con badge de alcance `General` o nombre de cooperativa y aviso de cooperativas desactivadas omitidas), modal de historial, tablas de parámetros nacionales y formulario de tarifa. shadcn-vue, `@lucide/vue`, tokens Soft Pop, claro/oscuro, sin emojis ni colores fijos.
  - Servicios `precios.service.ts`, `tarifas.service.ts` y `parametros.service.ts`, stores Pinia y composables (`usePriceForm`, `useBulkAdjustment`, `useRoutePrices`, `useCooperativaFares`); validaciones espejo en centavos enteros.
- **Pruebas**: pytest (validación `Decimal` de rango y múltiplo, redondeo, atomicidad, concurrencia de la vista previa, idempotencia, ajuste global del terminal omitiendo cooperativas desactivadas, 403 por rol y pertenencia, solo lectura con cooperativa desactivada, unicidad de nombre, auditoría, y enlace de notificaciones con guard simulado) y vitest (validadores, stores, composables, componentes y vistas).
- **Fuera de alcance**: gráfico spline de evolución, edición de tarifas nacionales/tasa desde la aplicación, verificación de pasajeros, cálculo del boleto en reservas y mensajes de ventanilla/impuestos en la interfaz de reservas (solo quedan documentados los enlaces y recordatorios).

## Capabilities

### New Capabilities
- `route-pricing`: Precio vigente, historial, precio fijo individual y ajuste porcentual masivo (vista previa, redondeo `$0.05`, control de concurrencia, idempotencia y atomicidad) de rutas generales y específicas, con supervisión del `ADMIN_GENERAL` y consulta de rutas adoptadas (RF-15, RF-16, CA-104 a CA-113).
- `terminal-fare-parameters`: Consulta de solo lectura de las tarifas preferenciales nacionales y la tasa de ingreso al andén del Terminal de Loja con su base normativa (RN-15.7, CA-114).
- `cooperative-fares`: Catálogo de tarifas propias por cooperativa (descuento/recargo porcentual, verificación, condiciones, baja lógica y unicidad por cooperativa) con aislamiento y bloqueo por cooperativa desactivada (RF-16, CA-115 a CA-121).

### Modified Capabilities
- `module-access-by-role`: la etiqueta del módulo del Administrador de Cooperativa cambia de "Tarifas específicas" a "Precios y tarifas específicas" (CP-24 y CP-27).

## Impact

- **Backend**
  - Nueva migración Alembic y modelos `RoutePriceHistory`, `PriceAdjustmentOperation`, `NationalFare`, `TerminalFee`, `CooperativaFare`; columna `current_price` en `Route`.
  - Nuevos repositorios, servicios (`route_pricing_service`, `cooperativa_fare_service`, `terminal_parameters_service`), esquemas, validadores de precio y routers bajo `/api/v1/precios-generales`, `/api/v1/precios-cooperativa`, `/api/v1/tarifas-cooperativa` y `/api/v1/parametros-tarifarios`.
  - Modificados: `AuditService`/`audit_logs` (campos adicionales), `core/permissions.py` (acceso de solo lectura con cooperativa desactivada), `main.py`, `models/__init__.py`, `RouteResponse` (campo de precio).
  - Sin dependencias nuevas previstas.
- **Frontend**: nuevas vistas, componentes, servicios y stores; cambios en `router/index.ts` y `DashboardLayout.vue`.
- **Seguridad e integridad**: RBAC por rol y pertenencia validada en backend; `Decimal` y `CHECK` en PostgreSQL; bloqueo de filas (`SELECT ... FOR UPDATE`) en ajustes masivos; sin datos sensibles en logs.
- **Alcance excluido**: turnos, buses y reservas (el precio vigente queda disponible para ellos).
