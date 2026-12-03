# Tasks

## 1. Base de Datos y Migración Alembic

- [x] 1.1 Actualizar los modelos SQLAlchemy `RoutePriceHistory`, `PriceAdjustmentOperation` (`backend/src/models/pricing.py`), `Bus` y `BusSeat` (`backend/src/models/bus.py`) con `'REVERSION'` en `ck_route_price_history_change_type`, campos de reversión (`reverted_at`, `reverted_by_user_id`, `revert_reason`, `revert_operation_id`) en `price_adjustment_operations` y los nuevos `CheckConstraint` de buses (`40–45`, `43–64`, primer piso `12–16`, `seat_number <= 64`); verificar que los modelos importan sin errores.
- [x] 1.2 Crear la migración Alembic correspondiente (con `upgrade()` y `downgrade()`), verificar datos de prueba previos incompatibles en `buses` si existieran y comprobar que `alembic upgrade head` se ejecuta sin errores.

## 2. Precios: Ajuste Masivo Positivo (1%–200%) y Reversión Parcial

- [x] 2.1 Actualizar `backend/src/core/pricing.py`, `backend/src/schemas/pricing_schemas.py` y `backend/src/services/route_pricing_service.py` para restringir el ajuste masivo a `[1.00, 200.00]` con mensaje `"El porcentaje debe estar entre 1% y +200%"` y bloquear solo por superar `$99.95`; verificar con `pytest` sobre validaciones de precios.
- [x] 2.2 Implementar en `backend/src/repositories/route_price_repository.py`, `backend/src/services/route_pricing_service.py`, `backend/src/api/v1/precios_generales_router.py` y `backend/src/api/v1/precios_cooperativa_router.py` los endpoints `GET /ajuste/ultimo-reversible`, `POST /ajuste/reversion/vista-previa` y `POST /ajuste/reversion/confirmar` (reversión parcial del último ajuste no revertido por alcance, omisión con motivo de rutas modificadas posteriormente o inactivas, control de versión/idempotencia, historial `REVERSION`, auditoría y `TripReservationGuard` + `NotificationService`).
- [x] 2.3 Actualizar y agregar pruebas backend (`pytest`) en la suite de precios cubriendo rango `1%–200%`, rechazo de `0%` y negativos, bloqueo `> $99.95`, vista previa y confirmación de reversión parcial, doble reversión rechazada, aislamiento por alcance (`GENERAL` vs `COOPERATIVA`) y notificaciones vía guard simulado; verificar que todas las pruebas backend de precios pasan.
- [x] 2.4 Actualizar frontend de precios (`frontend/src/lib/precios-validators.ts` o equivalente, `precios.service.ts`, `precios.store.ts`, `BulkAdjustmentDialog.vue`, `PriceHistoryDialog.vue`, `PreciosGeneralesView.vue`, `PreciosTarifasCooperativaView.vue` y nuevo diálogo `RollbackAdjustmentDialog.vue` usando componentes `shadcn-vue` e iconos `@lucide/vue`) para rango `1%–200%`, etiqueta `Reversión` en historial y botón + vista previa parcial de reversión del último ajuste masivo; actualizar y correr `npm run test:unit` para los specs de precios y tarifas.

## 3. Buses: Rangos de Asientos Consistentes con Ecuador

- [x] 3.1 Actualizar `backend/src/core/buses.py` y `backend/src/schemas/bus_schemas.py` a los rangos `ESTANDAR` (`40–45`), `DOBLE_PISO` (`43–64`) y primer piso (`12–16`, asignando la diferencia al segundo piso) con sus mensajes de error actualizados; actualizar y ejecutar `pytest` para los tests de buses y asientos verificando que pasen todos.
- [x] 3.2 Actualizar frontend de buses (`frontend/src/lib/bus-validators.ts`, `BusFormDialog.vue`, `BusBatchDialog.vue`) con los nuevos límites (`40–45`, `43–64`, primer piso `12–16`), mostrando en vivo el cálculo de asientos del segundo piso (`capacidad - primer_piso`); actualizar y ejecutar `npm run test:unit` para los specs de buses verificando que pasen todos.

## 4. Rutas: Creación Automática de Ruta de Retorno

- [x] 4.1 Extender `RouteCreate` (`create_return_route: bool = True`) y `RouteDetailResponse` (`return_route_created`, `return_route_skipped_existing`, `return_route_id`, `message`) en `backend/src/schemas/route_schemas.py`, e implementar la creación síncrona de la ruta de retorno en `RouteService.create_general_route` y `CooperativaRouteService.create_specific_route` (intercambio de Origen/Destino, paradas invertidas, conservación de distancia/tiempo/sufijo/descripción, omisión sin duplicar con `"Ruta registrada. La ruta de retorno ya existía"` si ya existe, auditoría independiente e independencia posterior).
- [x] 4.2 Actualizar y agregar pruebas backend (`pytest`) de rutas generales y de cooperativa cubriendo creación con retorno automático, inversión de paradas intermedias, opción desmarcada (`create_return_route=False`), retorno ya existente omitido sin duplicar e independencia posterior al editar/desactivar; verificar que todas las pruebas backend de rutas pasan.
- [x] 4.3 Actualizar frontend de rutas (`rutas.service.ts`, `rutas.store.ts`, formulario de creación de rutas, `RutasGeneralesView.vue` y `RutasCooperativaView.vue`) agregando el checkbox **"Crear también la ruta de retorno"** marcado por defecto en modo creación y mostrando el mensaje informativo devuelto por el backend; actualizar y ejecutar `npm run test:unit` para los specs de rutas verificando que pasen todos.

## 5. Verificación Integral

- [x] 5.1 Ejecutar la suite completa de backend (`pytest`), la suite completa de frontend (`npm run test:unit`) y la verificación de tipos/lint (`npm run lint`) comprobando cero fallos y cero errores de compilación.

## Workflow follow-up

- Archivar el cambio con `/opsx-archive` una vez completada y revisada la implementación.
- Verificar que los specs principales queden sincronizados tras el archivo.
