# Tasks

## 1. Reglas compartidas y modelo de datos

- [x] 1.1 Crear `core/buses.py` con constantes con nombre (rangos de número, capacidad por tipo, tamaño de lote, mínimo de asientos activos, año mínimo, patrón de placa) y funciones de normalización/validación; verificar con tests unitarios de límites, placa en minúsculas/con espacios y año máximo (`pytest backend/tests/test_bus_validators.py`)
- [x] 1.2 Crear modelos `Bus` y `BusSeat` (enums de tipo y estado, relación con cooperativa) y exportarlos en `models/__init__.py`; verificar que la aplicación importa sin errores
- [x] 1.3 Crear la migración Alembic encadenada tras `d6b1e5f2a3c4` con tablas, `UNIQUE(cooperativa_id, bus_number)`, `UNIQUE(plate)`, `UNIQUE(bus_id, seat_number)` y checks de rango; verificar `alembic upgrade head` y `alembic downgrade -1` sobre una base limpia
- [x] 1.4 Ampliar `TripReservationGuard` y `NoopTripReservationGuard` con historial del bus, impacto de desactivación y reservas activas por asiento; verificar con tests del Noop (siempre sin asociaciones) y de la inyección de un guard simulado

## 2. Backend: repositorios y servicios

- [x] 2.1 Implementar `BusRepository` y `BusSeatRepository` (listado filtrado y paginado por cooperativa, búsqueda por número/placa, consulta con `FOR UPDATE`, existencia de números y placas en bloque, inserción masiva); verificar con tests de repositorio contra la base de pruebas
- [x] 2.2 Implementar el sincronizador de asientos (plan de actualizar piso, crear y eliminar, y cálculo del piso por asiento) y verificar con tests de: generación estándar y doble piso, cambio de distribución conservando estados, aumento, reducción y rechazo por menos de 10 activos
- [x] 2.3 Implementar `BusService` para alta individual y edición (unicidad, normalización, bloqueo estructural vía guard, pertenencia con HTTP 403, sincronización de asientos); verificar con tests de cada regla de RN-17.2, RN-17.5 y RN-18.4
- [x] 2.4 Implementar el registro por lote atómico (validación completa por fila, duplicados internos, límite de 30 y de 999, un `operation_id` compartido, mapeo de `IntegrityError` a errores por fila); verificar que ninguna fila falla parcialmente y que un lote revertido no deja eventos de éxito
- [x] 2.5 Implementar cambios de estado (alternar servicio/reposo, baja lógica, reactivación con estado destino obligatorio) y consulta de impacto con el guard; verificar con tests de transiciones válidas e inválidas y de guard simulado con turno en curso y con turnos futuros
- [x] 2.6 Implementar la gestión de asientos (listado, activar/desactivar, regla de mínimo de 10 activos, asientos con reservas activas vía guard); verificar con tests de límite exacto de 10 activos
- [x] 2.7 Registrar auditoría `BUSES` (`BUS`/`BUS_SEAT`, valores anterior y nuevo, eliminados por reducción, rechazos con `record_after_rollback`); verificar con tests de éxito, rechazo y error sin datos sensibles

## 3. Backend: API y permisos

- [x] 3.1 Crear schemas `BusCreate`, `BusBatchCreate`, `BusUpdate`, `BusStatusUpdate`, `BusResponse`, `BusSeatResponse` y `BusSeatStatusUpdate`, sin exponer modelos ORM; verificar con tests de schemas
- [x] 3.2 Crear el router `/api/v1/buses` (listado, detalle, alta, lote, edición, estado, asientos, impacto) con `require_role` y `require_cooperativa_member`/`require_active_cooperativa` según sea lectura o escritura, y registrarlo en `main.py`; verificar con tests de API de 403 por rol (incluido solo `ADMIN_GENERAL`), bus de otra cooperativa, cooperativa desactivada (lectura permitida, escritura 403) y usuario con `ADMIN_COOPERATIVA` más otro rol autorizado
- [x] 3.3 Ejecutar la suite completa del backend y confirmar que no hay regresiones (`pytest`)

## 4. Frontend: servicios, validación y estado

- [x] 4.1 Crear tipos y `services/buses.service.ts` (listado, alta, lote, edición, estado, asientos, impacto); verificar con tests de servicio sobre URLs, métodos y manejo de errores 403/422
- [x] 4.2 Crear `lib/bus-validators.ts` espejando las reglas del backend y verificar con tests de límites, placa y capacidad por tipo y distribución por piso
- [x] 4.3 Crear `buses.store.ts` y composables (`useBuses`, `useBusBatch`, `useBusSeats`) con autocompletado de secuencia del lote y estado de carga/error; verificar con tests de store y composables

## 5. Frontend: interfaz

- [x] 5.1 Crear `BusesView` con listado, búsqueda, filtros, estado vacío, indicador de asientos activos sobre total y bloqueo «Cooperativa desactivada»; verificar con tests de vista y comprobar en navegador en modo claro y oscuro
- [x] 5.2 Crear `BusFormDialog` para alta y edición con estructura en solo lectura cuando está bloqueada y editable para buses inactivos; verificar con tests de componente de validaciones y bloqueo
- [x] 5.3 Crear `BusBatchDialog` con parámetros base, tabla editable, errores por fila y límites de 30 y 999; verificar con tests de componente y una alta de lote real en navegador
- [x] 5.4 Crear `BusStatusDialog` (servicio/reposo, desactivar con impacto, reactivar eligiendo estado obligatorio); verificar con tests de componente de cada flujo
- [x] 5.5 Crear `BusSeatMapDialog` con croquis por piso (2 + 2 por fila, última fila incompleta), contador y mensaje del mínimo de 10 activos; verificar con tests de componente y revisión visual con bus estándar y de dos pisos
- [x] 5.6 Apuntar la ruta `buses` a `BusesView` en el router y ajustar el comportamiento de placeholder del menú; verificar con tests de router y de `DashboardLayout`
- [x] 5.7 Revisar que la interfaz usa solo shadcn-vue, tokens Soft Pop, iconos `@lucide/vue`, sin emojis ni colores fijos; verificar con `npm run lint` y `npm run test:unit`

## 6. Integración final

- [x] 6.1 Recorrer manualmente los flujos de [submodule07.md](../../requirements/cooperatives/submodule07.md) (CA-127 a CA-141, salvo los marcados PENDIENTE) con un `ADMIN_COOPERATIVA`, uno de otra cooperativa y una cooperativa desactivada; verificar cada resultado esperado
- [x] 6.2 Validar el cambio con `openspec validate gestion-buses-asientos` y confirmar que no hay errores (la única advertencia esperada es el uso de "DEBE" en español en el delta de `module-access-by-role`, que mantiene el estilo del spec existente)

## Mejoras

- [x] 7.1 Restringir a solo dígitos y longitud máxima los campos numéricos en `BusFormDialog` y `BusBatchDialog` (parámetros base y tabla rápida de lote): número de bus y número inicial a 3 dígitos, cantidad de buses/asientos totales/primer piso a 2 dígitos y año de fabricación a 4 dígitos; verificar con tests unitarios de sanitización y de componentes
- [x] 7.2 Actualizar el límite máximo del año de fabricación al año actual (sin `+ 1`) en `submodule07.md`, el spec delta `bus-management`, `core/buses.py`, `lib/bus-validators.ts` y sus pruebas unitarias; verificar con `pytest`, `npm run lint`, `npm run type-check` y `npm run test:unit`

## Workflow follow-up

- Sustituir `NoopTripReservationGuard` y activar los CA pendientes (CA-135 y CA-141) al implementar el Submódulo 08 (Turnos).
- Archivar el cambio tras la revisión y verificar la sincronización con `openspec/specs`.
