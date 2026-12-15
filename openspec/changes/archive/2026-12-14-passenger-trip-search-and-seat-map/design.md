# Design

## Context

Los submódulos 03–08 ya implementan cooperativas, rutas, tarifas, buses, turnos (`Trip`, `TripSeat`, `Frequency`) y el cálculo de estado efectivo y de ventanas de venta (`backend/src/core/trips.py`, `trip_serializer.py`). Todos sus `GET` exigen rol administrativo y filtran por `current_user.cooperativa_id`, por lo que no sirven para el pasajero. `/dashboard/reservas` apunta hoy a `ModulePlaceholderView`. Las decisiones de producto están en `openspec/requirements/cooperatives/submodule09.md` (ver `proposal.md` para la motivación). No hay cambios de esquema.

## Goals / Non-Goals

**Goals:**
- Exponer lectura pública (sin JWT) con DTOs públicos, reutilizando modelos y reglas de elegibilidad ya existentes.
- Entregar la vista de Reservas con pestañas, buscador, detalle y croquis de solo lectura, siguiendo Router → Service → Repository y Component → Composable/Store → API Service.

**Non-Goals:**
- Selección interactiva de asientos, paso 3, historial, flujo de ventanilla, amenidades del bus, landing page, rate limiting avanzado ni caché.

## Decisions

1. **Router nuevo `catalogo_router.py` (prefijo `/catalogo`), sin `get_current_user`.** Alternativa: relajar los `GET` existentes. Se descarta porque mezclaría DTOs administrativos con públicos y rompería el filtrado por cooperativa. Endpoints: `GET /catalogo/cooperativas`, `/catalogo/cooperativas/{id}/frecuencias`, `/catalogo/localidades`, `/catalogo/turnos` (query `origin_id`, `destination_id`, `date`), `/catalogo/turnos/{id}`, `/catalogo/turnos/{id}/asientos`. Se registra en `main.py` bajo `/api/v1`. No hereda `AuditedTurnosRoute` (consultas públicas de solo lectura).
2. **Servicios y repositorios nuevos de solo lectura** (`public_catalog_service.py`, `public_trip_search_service.py`, más consultas en repositorios existentes o `public_catalog_repository.py`), con SQL solo en repositorios. La elegibilidad reutiliza `compute_effective_status`, `can_sell_online` y `trip_eligibility` en lugar de duplicar reglas; las consultas SQL prefiltran por fecha local, bus asignado, cooperativa y ruta activas/no suspendidas, y el estado efectivo y la ventana se confirman en Python.
3. **Schemas públicos dedicados** (`public_catalog_schemas.py`): cooperativa sin `ruc` ni administradores; asiento con `seat_number`, `floor`, `status` sin `block_reason`/`block_origin`/usuario; turno con campos de bus limitados (unidad, tipo, marca, placa omitida salvo decisión posterior). Nunca se devuelve un modelo ORM.
4. **Precio efectivo en función pura** (`core/pricing.py` o módulo existente de precios): `round_up_to_step(base * (1 + pct/100), 0.05)` usando `Decimal`; devuelve `None` si no hay `current_price` y el frontend muestra «Tarifa por confirmar». El redondeo es **hacia arriba** al múltiplo de `0.05` (supuesto por defecto, coherente con la skill de criterios), con `Decimal` para evitar errores de coma flotante y constante nombrada `PRICE_ROUNDING_STEP`.
5. **Validación de búsqueda en backend:** `origin_id != destination_id` y `date >= hoy` (hora Ecuador) con HTTP 422; el frontend replica las reglas para evitar la petición, sin confiar solo en ellas.
6. **Turnos agotados incluidos** en la respuesta con `available_seats = 0`; el frontend los deshabilita. El filtro por cooperativa es del lado del cliente sobre los resultados.
7. **Frontend:** `ReservasView.vue` reemplaza al placeholder en la ruta `reservas`, con pestañas (shadcn-vue si existe `tabs`, si no botones con tokens del tema). Capas: `services/catalogo.service.ts` → `stores/reservas.store.ts` / composables (`useCatalogoCooperativas`, `useTripSearch`, `useSeatMapView`) → componentes en `components/reservas/` (tarjeta de cooperativa, modal de frecuencias, formulario de búsqueda, tarjeta de turno, modal de detalle, breadcrumb, croquis). El croquis reutiliza `buildFloorDeckRows` de `lib/bus-validators.ts`. El salto desde RF-11 se hace con estado en el store (no query params) que dispara la búsqueda; la fecha sugerida se calcula con una función pura sobre `weekdays` y `valid_from/valid_until`.
8. **Estilos:** solo tokens semánticos del tema Soft Pop; verde y rojo suaves mediante tokens existentes o variantes con opacidad (`bg-primary/15`, `bg-destructive/15`) tras comprobar los tokens disponibles en `index.css`; sin emojis, iconos de `@lucide/vue`.
9. **Acceso en frontend:** la ruta `reservas` mantiene `requiresRoles: ['SECRETARIA_COOPERATIVA', 'PASAJERO']`; como todo usuario tiene `PASAJERO`, no hay conflicto con roles combinados. Se actualiza el spec `module-access-by-role`.

## Risks / Trade-offs

- [Endpoints sin autenticación pueden ser abusados] → Límites de paginación/tamaño, DTOs mínimos, sin datos sensibles; rate limiting queda como mejora futura.
- [Redondeo hacia arriba vs. al más cercano no fue especificado] → Se asume hacia arriba; está centralizado en una sola función para cambiarlo fácilmente.
- [Estado efectivo calculado en Python sobre muchos turnos] → Prefiltrado SQL por fecha local, ruta y cooperativa; el volumen diario por ruta es acotado.
- [Divergencia entre prototipo y datos reales] → Se muestran solo atributos existentes; amenidades quedan como trabajo futuro.
- [Exposición de placa del bus] → Decisión por defecto: no incluirla en el DTO público hasta definirlo.
