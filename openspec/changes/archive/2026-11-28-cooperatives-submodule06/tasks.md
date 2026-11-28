# Tasks

## 1. Base de datos y modelos

- [x] 1.1 Agregar `current_price` con `CHECK` (rango `0.35`–`99.95`, múltiplo de `0.05`) a `Route` y crear los modelos `RoutePriceHistory`, `PriceAdjustmentOperation`, `NationalFare`, `TerminalFee` y `CooperativaFare` (índices, `CHECK` por tipo y único `(cooperativa_id, lower(name))`); registrar en `models/__init__.py` y verificar que los modelos se importan sin error.
- [x] 1.2 Ampliar `AuditLog` con `user_role`, `cooperativa_id`, `operation_id`, `old_value`, `new_value` y `reason` (nulos) y verificar que los tests existentes de auditoría siguen pasando.
- [x] 1.3 Crear la migración Alembic encadenada a `c5a9d3e4f1b2` con la semilla de tarifas nacionales (50% en cuatro grupos) y tasa del terminal (`$0.10` y `$0.05`) con su base normativa; verificar `alembic upgrade head` y `alembic downgrade -1` sobre una base limpia.

## 2. Validación y lógica monetaria

- [x] 2.1 Implementar el módulo de precios (`validate_price`, `round_up_to_step`, constantes) con `Decimal`; verificar con pytest los casos `0.30`, `0.35`, `0.67`, `2.99`, `99.95`, `100.00`, `1.848`→`1.85`, `1.904`→`1.95` y `1.40`→`1.40`.
- [x] 2.2 Implementar validadores y DTOs Pydantic (`PriceFixedRequest`, `AdjustmentPreviewRequest/Response`, `AdjustmentConfirmRequest`, `PriceHistoryResponse`, `CooperativaFareCreate/Update/Response`, `NationalFareResponse`, `TerminalFeeResponse`) con porcentaje `-50`–`+200` distinto de 0 y mensajes de error del spec; verificar con tests de validadores.

## 3. Repositorios y servicios de precios

- [x] 3.1 Crear `RoutePriceRepository` (lectura de rutas por alcance, bloqueo `FOR UPDATE ORDER BY id`, historial, operaciones de ajuste, agrupación de específicas por cooperativa) y verificar con tests de repositorio.
- [x] 3.2 Implementar `RoutePricingService.set_fixed_price` (alcance, inactivas permitidas, historial en la misma transacción, sin historial si no hay cambio) y verificar con tests incluidos 403 de ruta ajena o general adoptada.
- [x] 3.3 Implementar `RoutePricingService.preview_adjustment` (elegibles activas con precio, omitidas, filas `CAMBIA`/`SIN_CAMBIO`/`FUERA_DE_RANGO`, `operation_id` y `version`) y verificar con tests de CA-107, CA-108 y CA-110.
- [x] 3.4 Implementar `RoutePricingService.confirm_adjustment` (versión obsoleta 409, fuera de rango 422, `UNIQUE(operation_id)` 409, atomicidad, sin evento cuando no hay cambios) y verificar con tests de concurrencia simulada, reintento duplicado y reversión total.
- [x] 3.5 Integrar la auditoría con intentos `SUCCESS`/`REJECTED`/`ERROR`, valores anterior y nuevo e identificador de operación, persistiendo los rechazos tras `rollback`; verificar con tests de auditoría de cada resultado.

## 4. Tarifas de cooperativa y parámetros

- [x] 4.1 Crear `CooperativaFareRepository` y `CooperativaFareService` (crear, editar, activar/desactivar, normalización de nombre, unicidad insensible a mayúsculas, rangos por tipo, sin borrado, `signed_percentage`, auditoría) y verificar con tests de CA-115 a CA-120 y de aislamiento 403.
- [x] 4.2 Crear `TerminalParametersService` y repositorios de solo lectura para `national_fares` y `terminal_fees`; verificar con test de que devuelve la semilla y de que no existen rutas de escritura (405/404).

## 5. Permisos y routers

- [x] 5.1 Agregar en `core/permissions.py` la dependencia `require_cooperativa_member` (lecturas con cooperativa desactivada) y mantener `require_active_cooperativa` para escrituras; verificar con tests de permisos (lectura 200, escritura 403 con `COOPERATIVA_ASIGNADA_INACTIVA`).
- [x] 5.2 Crear `precios_generales_router` (solo `ADMIN_GENERAL`: listado, precio fijo, vista previa, confirmar, historial y específicas agrupadas con historial de solo lectura), registrarlo en `main.py` y verificar con tests de API de CA-104 a CA-111 y 403 por rol.
- [x] 5.3 Crear `precios_cooperativa_router` (adoptadas en solo lectura, rutas específicas, precio fijo, ajuste, historial) con pertenencia desde `current_user.cooperativa_id` y verificar con tests de CA-112, CA-113, CA-121 y aislamiento entre cooperativas.
- [x] 5.4 Crear `tarifas_cooperativa_router` y `parametros_router` (`GET /parametros-tarifarios`), exponer `current_price` en `RouteResponse` y verificar con tests de API de CA-114 a CA-120 sin regresiones en tests de rutas de Submódulo 05.

## 6. Frontend: servicios, validación y estado

- [x] 6.1 Implementar el módulo de validación de precios en centavos enteros (rango, múltiplo de 5, redondeo hacia arriba, porcentaje) con mensajes del spec y verificar con tests vitest equivalentes a los de backend.
- [x] 6.2 Crear `precios.service.ts`, `tarifas.service.ts` y `parametros.service.ts` con tipos estrictos (sin `any`) y verificar con tests de servicio sobre URLs, cuerpos y manejo de errores 403/409/422.
- [x] 6.3 Crear stores `precios.store.ts` y `tarifas.store.ts` y composables `usePriceForm`, `useBulkAdjustment`, `useRoutePrices` y `useCooperativaFares` (descartan `operation_id` y `version` al cerrar o cambiar el porcentaje); verificar con tests de stores y composables.

## 7. Frontend: componentes y vistas

- [x] 7.1 Crear `PriceFixedDialog`, `PriceHistoryDialog`, `RoutePriceTable` y `TerminalParametersCard` con shadcn-vue, `@lucide/vue` y tokens del tema; verificar con tests de componentes (validaciones, estado "Sin precio", historial ordenado, sin controles de edición en parámetros).
- [x] 7.2 Crear `BulkAdjustmentDialog` con tabla `Ruta | Precio Actual | Calculado | Precio Nuevo`, aviso de omitidas, filas en error, estado "Sin cambio" y confirmación deshabilitada; verificar con tests de CA-107, CA-108 y CA-109.
- [x] 7.3 Crear `CooperativaFareFormDialog` y `CooperativaFareTable` (tipo, porcentaje con signo automático, verificación, condiciones, estado, confirmaciones) y verificar con tests de CA-115 a CA-120.
- [x] 7.4 Crear `PreciosGeneralesView.vue` (parámetros, rutas generales, sección de rutas específicas por cooperativa en solo lectura) y reemplazar el placeholder `precios-generales`; verificar con tests de vista y con `npm run lint`.
- [x] 7.5 Crear `PreciosTarifasCooperativaView.vue` con pestañas "Precios de rutas" y "Tarifas", mensaje único "Cooperativa desactivada" cuando aplique, y reemplazar el placeholder `tarifas`; verificar con tests de vista (CA-112, CA-114, CA-121).
- [x] 7.6 Renombrar a "Precios y tarifas específicas" la etiqueta del menú en `DashboardLayout.vue`, `router/index.ts` y las pruebas existentes de acceso por rol; verificar con `DashboardLayout.spec.ts` y `router.spec.ts` actualizados.

## 8. Integración y cierre

- [x] 8.1 Ejecutar `pytest`, `npm run test:unit`, `npm run lint` y `npm run type-check` y verificar que todo pasa sin regresiones en Submódulos 01–05.
- [x] 8.2 Revisar manualmente los escenarios CA-104 a CA-121 con ambos roles en modo claro y oscuro, comprobando auditoría y ausencia de notificaciones, y registrar el resultado.
- [x] 8.3 Ejecutar `openspec validate cooperatives-submodule06` y verificar que pasa sin errores estructurales (`valid: true`; con `--strict` únicamente emite advertencias de idioma RFC 2119 por usar `DEBE` en español).

## 9. Actualizaciones de alcance (`/opsx-update`)

- [x] 9.1 Actualizar `RoutePriceRepository` y `RoutePricingService` para que el ajuste porcentual masivo del `ADMIN_GENERAL` abarque todas las rutas activas con precio del terminal (generales y específicas de cooperativas activas), omitiendo rutas específicas de cooperativas desactivadas (`COOPERATIVA_INACTIVA`), manteniendo el precio fijo del `ADMIN_GENERAL` exclusivo para rutas generales y el ajuste del `ADMIN_COOPERATIVA` exclusivo para sus propias rutas; incluir `scope_label`, `cooperativa_name` y `omitted_inactive_cooperativa_count` en la vista previa y verificar con pytest (CA-112).
- [x] 9.2 Extender `TripReservationGuard` / `NoopTripReservationGuard` (`src/services/trip_guard.py`) con `get_affected_passengers_for_routes(route_ids)` y `get_affected_passengers_for_fare(fare_id)` e inyectar guard + `NotificationService` en `RoutePricingService` y `CooperativaFareService` para notificar tras `COMMIT` a pasajeros con reservas futuras vigentes en cambio fijo, ajuste porcentual con cambios efectivos y desactivación de tarifa (sin notificar a `ADMIN_COOPERATIVA`); verificar con pruebas unitarias usando un guard simulado (CA-113, CA-114, CA-126).
- [x] 9.3 Actualizar `precios.service.ts` y `BulkAdjustmentDialog.vue` para mostrar en cada fila de la vista previa del ajuste del `ADMIN_GENERAL` el badge de alcance (`General` o nombre de cooperativa) y el aviso de rutas omitidas por cooperativa desactivada; verificar con pruebas Vitest de `BulkAdjustmentDialog` y `PreciosGeneralesView`.
- [x] 9.4 Ejecutar `pytest`, `npm run test:unit`, `npm run lint`, `npm run type-check` y `openspec validate cooperatives-submodule06` verificando que todas las pruebas y validaciones pasan sin regresiones.

## 10. Mejoras

- [x] 10.1 Incorporar un modal de confirmación explícita previo a aplicar el ajuste porcentual masivo tanto en alcance general del terminal (`ADMIN_GENERAL`) como en rutas específicas de cooperativa (`ADMIN_COOPERATIVA`); verificar con pruebas de componente en `BulkAdjustmentDialog`.
- [x] 10.2 Centrar el encabezado y las etiquetas (`Fijo` / `Porcentaje`) de la columna "Modalidad" en el modal de historial de precios (`PriceHistoryDialog.vue`) para mejorar su presentación visual; verificar con pruebas de componente.
- [x] 10.3 Diferenciar con el token semántico primario (`bg-primary text-primary-foreground`) la pestaña activa entre "Precios de rutas" y "Tarifas" en `PreciosTarifasCooperativaView.vue` manteniendo compatibilidad claro/oscuro; verificar con pruebas de vista, `npm run lint` y `npm run type-check`.

## Workflow follow-up

- Archivar el cambio tras la revisión y sincronizar las specs con `openspec-sync-specs`.
- Actualizar `docs` o `.env.example` solo si se añadieran variables (no previstas).
