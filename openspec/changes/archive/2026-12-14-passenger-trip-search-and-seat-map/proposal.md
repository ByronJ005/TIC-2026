# Proposal

## Why

El módulo **Reservas** (`/dashboard/reservas`) sigue siendo un placeholder, y los pasajeros no pueden consultar cooperativas, buscar turnos ni ver los asientos disponibles: todos los `GET` existentes de cooperativas, frecuencias, turnos y asientos están restringidos a administradores y filtrados por su propia cooperativa. Este submódulo (09) habilita el primer tramo del flujo de reserva (consulta pública de solo lectura) reutilizando lo ya construido en los submódulos 03–08, y deja listos los endpoints para una futura landing pública.

## What Changes

- Nuevos endpoints `GET` públicos (sin JWT) bajo `/api/v1/catalogo/...`, con DTOs públicos (sin `ruc`, administradores ni `block_reason`):
  - Cooperativas activas y sus frecuencias activas.
  - Catálogo completo de localidades.
  - Búsqueda de turnos por origen, destino (coincidencia exacta de ruta) y fecha, en orden cronológico, solo turnos `PROGRAMADO` con bus, cooperativa/ruta activas y no suspendidas y venta en línea abierta; incluye agotados.
  - Detalle de turno (con paradas intermedias) y croquis de asientos del turno (sin motivos internos de bloqueo).
  - Precio efectivo = `current_price * (1 + recargo/100)` redondeado a múltiplo de `$0.05`; sin precio → «Tarifa por confirmar».
- Reemplazo de `ModulePlaceholderView` en `/dashboard/reservas` por una vista con pestañas **Reservar**, **Historial** (pendiente) y **Cooperativas**:
  - **Cooperativas (RF-11):** tarjetas con logo protagonista, modal de frecuencias y botón *Reservar* que precarga origen, destino, fecha sugerida y filtro de cooperativa, y busca automáticamente.
  - **Reservar (RF-22/23/24):** breadcrumb `1. Salidas → 2. Asientos → 3. Ocupantes` (paso 3 deshabilitado), buscador con validaciones, tarjetas con etiqueta de cooperativa, filtro por operadora, estado «Agotado», estado vacío, modal de detalle y croquis de asientos de solo visualización (1 o 2 pisos).
- Ajuste del spec `module-access-by-role`: «Reservas» deja de ser vista en construcción.
- Sin cambios de base de datos ni migraciones. Sin selección interactiva de asientos, paso 3, historial ni flujo de ventanilla (módulo de Reservas posterior).

## Capabilities

### New Capabilities
- `public-cooperative-directory`: consulta pública de cooperativas activas y sus frecuencias activas, y salto a la búsqueda de turnos.
- `passenger-trip-search`: catálogo de localidades, búsqueda pública de turnos elegibles, tarifa efectiva, filtro por operadora, agotados y detalle de turno con paradas.
- `passenger-seat-map-view`: croquis público de asientos de un turno por piso y estado, en solo visualización.

### Modified Capabilities
- `module-access-by-role`: el módulo «Reservas» presenta su interfaz real (pestañas y flujo de búsqueda) en lugar de la vista en construcción.

## Impact

- **Backend:** nuevo router público `catalogo` (con servicios y repositorios de solo lectura reutilizando `Trip`, `Route`, `Frequency`, `Cooperativa`, `TripSeat`), nuevos schemas públicos, helper de precio efectivo y tests.
- **Frontend:** nueva vista de reservas con componentes (tarjetas, modal de frecuencias, buscador, tarjeta de turno, modal de detalle, croquis), servicio `catalogo.service.ts`, store/composables, ruta `/dashboard/reservas` actualizada y tests unitarios.
- **Seguridad:** endpoints sin autenticación; DTOs deben omitir datos internos; considerar límites de consulta.
- **Sin dependencias nuevas** ni cambios de esquema.
