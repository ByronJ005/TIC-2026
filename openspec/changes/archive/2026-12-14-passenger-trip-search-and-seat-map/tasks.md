# Tasks

## 1. Backend: precio efectivo y schemas públicos

- [x] 1.1 Implementar la función pura de precio efectivo (base + recargo %, redondeo hacia arriba al múltiplo de `0.05` con `Decimal`, `None` sin precio base) y verificar con tests unitarios de límites, recargo nulo y precio nulo (`pytest backend/tests/test_public_pricing.py`)
- [x] 1.2 Crear `public_catalog_schemas.py` con DTOs públicos (cooperativa, frecuencia, localidad, turno, detalle con paradas, asiento) y verificar con tests que no incluyen `ruc`, administradores, `block_reason`, `block_origin` ni usuarios

## 2. Backend: repositorios y servicios de solo lectura

- [x] 2.1 Añadir consultas en repositorios para cooperativas activas, frecuencias activas por cooperativa, localidades y turnos por origen/destino/fecha; verificar con tests de repositorio sobre SQLite/Postgres de pruebas
- [x] 2.2 Implementar `PublicCatalogService` (cooperativas, frecuencias, localidades) y verificar con tests que excluye cooperativas inactivas y rutas inactivas
- [x] 2.3 Implementar `PublicTripSearchService` (validación origen≠destino y fecha>=hoy hora Ecuador, elegibilidad, orden cronológico, agotados incluidos, precio efectivo, detalle con paradas, croquis sin datos internos) reutilizando estado efectivo y `can_sell_online`; verificar con tests por cada criterio de exclusión (sin bus, cancelado, fuera de ventana, ruta suspendida, cooperativa inactiva, parada intermedia)

## 3. Backend: router público

- [x] 3.1 Crear `catalogo_router.py` sin dependencia de autenticación con los seis endpoints GET, registrarlo en `main.py` bajo `/api/v1` y verificar con tests de API sin token (200), parámetros inválidos (422) y turno/cooperativa inexistente (404)
- [x] 3.2 Verificar con un test que un usuario con roles `ADMIN_COOPERATIVA` + `PASAJERO` obtiene todas las cooperativas activas y no solo la propia

## 4. Frontend: servicio, estado y lógica

- [x] 4.1 Crear `catalogo.service.ts` con tipos y llamadas a los endpoints públicos y verificar con tests unitarios que mockean `apiClient`
- [x] 4.2 Crear validadores y utilidades (validación de búsqueda, cálculo de fecha sugerida según `weekdays`, formato de tarifa y «Tarifa por confirmar») en `lib/` y verificar con tests unitarios (`npm run test:unit`)
- [x] 4.3 Crear store/composables (`useCatalogoCooperativas`, `useTripSearch`, `useSeatMapView`) incluyendo el salto desde frecuencia con búsqueda automática y filtro por cooperativa; verificar con tests de store/composable

## 5. Frontend: interfaz de Reservas

- [x] 5.1 Crear `ReservasView.vue` con pestañas Reservar, Historial (marcador pendiente) y Cooperativas, reemplazar `ModulePlaceholderView` en la ruta `reservas` y verificar con un test de vista y de router que `PASAJERO` y `SECRETARIA_COOPERATIVA` acceden
- [x] 5.2 Implementar pestaña Cooperativas (tarjetas con logo destacado y respaldo, estado vacío, modal de frecuencias con botón «Reservar») y verificar con tests de componente de los estados con/sin logo, con/sin frecuencias
- [x] 5.3 Implementar el paso «Salidas» (breadcrumb, buscador con catálogo completo, intercambio origen/destino, validaciones, tarjetas con etiqueta de cooperativa, filtro por operadora, «Agotado», estado vacío) y verificar con tests de componente
- [x] 5.4 Implementar el modal de detalle del turno (paradas ordenadas o «Ruta directa (sin paradas intermedias)», botón «Seleccionar asientos» deshabilitado si agotado) y verificar con tests de componente
- [x] 5.5 Implementar el paso «Asientos» (encabezado, leyenda, croquis de 1 o 2 pisos con colores de tokens semánticos, «No disponible» sin motivo, solo visualización, «Volver a salidas», paso 3 deshabilitado) y verificar con tests de componente que clic en asiento no selecciona

## 6. Integración y documentación

- [x] 6.1 Ejecutar `pytest` y `npm run test:unit` y `npm run lint` y verificar que pasan sin regresiones
- [X] 6.2 Verificar manualmente el flujo completo en navegador (Cooperativas → Reservar → detalle → asientos → volver, en modo claro y oscuro) contra los criterios `CA-160` a `CA-166` de `submodule09.md`
- [x] 6.3 Aplicar el delta de `module-access-by-role` (vía archivo del cambio) y verificar con `openspec validate passenger-trip-search-and-seat-map`

## Workflow follow-up

- Archivar el cambio tras la revisión y verificar los specs principales resultantes.
