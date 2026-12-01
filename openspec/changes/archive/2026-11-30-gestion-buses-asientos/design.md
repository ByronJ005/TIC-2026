# Design

## Context

Ver [proposal.md](proposal.md) para la motivación y [submodule07.md](../../requirements/cooperatives/submodule07.md) para las reglas completas.

Estado actual relevante:
- Backend FastAPI con capas Router → Service → Repository y routers versionados en `/api/v1`, registrados en `main.py`. Los submódulos previos (rutas de cooperativa, tarifas) ya resuelven rol, pertenencia y cooperativa desactivada con `require_role`, `require_cooperativa_member` (lectura) y `require_active_cooperativa` (escritura) de `core/permissions.py`.
- `AuditService` (`record` y `record_after_rollback`, esta última persiste en una sesión independiente para sobrevivir a rollbacks) y `AuditContext` con `operation_id`, valores anterior y nuevo y motivo. Los servicios existentes usan los resultados `SUCCESS`/`REJECTED`/`ERROR`.
- `TripReservationGuard` (Protocol) con implementación `NoopTripReservationGuard` expone hoy solo consultas por ruta y tarifa.
- Frontend Vue 3 con `views/`, `components/`, `composables/`, `services/*.service.ts` y stores Pinia; la ruta `buses` y el ítem de menú existen, pero apuntan al placeholder. Migraciones con Alembic en `backend/alembic/versions`.
- Restricción de arquitectura: routers sin SQL, lógica en Services, SQL solo en Repositories, DTOs separados, permisos solo en `permissions.py`, tokens Soft Pop e iconos `@lucide/vue`.

## Goals / Non-Goals

**Goals:**
- Modelar buses y asientos con las garantías de integridad en PostgreSQL que exige la especificación.
- Concentrar las reglas (estados, mínimo de activos, bloqueo estructural, sincronización de asientos) en un único lugar testeable.
- Dejar el guard preparado para que Turnos lo sustituya sin tocar los servicios de buses.

**Non-Goals:**
- Turnos, `PENDIENTE_REPROGRAMACION`, «Turnos afectados», horario de operación, reasignación de reservas y notificaciones a pasajeros (Submódulo 08 y Reservas).
- Atributos adicionales por asiento (tipo, coordenadas) y edición del número de asiento.
- Vista de buses para `ADMIN_GENERAL`.

## Decisions

**1. Tablas `buses` y `bus_seats`, con `seat_count` derivado.**
`buses`: `id`, `cooperativa_id` (FK), `bus_number` (smallint), `plate` (varchar), `bus_type` (`ESTANDAR`/`DOBLE_PISO`), `seat_count`, `first_floor_seat_count` (nulo para `ESTANDAR`), `brand`, `manufacture_year`, `status` (`EN_SERVICIO`/`EN_REPOSO`/`INACTIVO`), timestamps. `bus_seats`: `id`, `bus_id` (FK, cascade), `seat_number`, `floor`, `is_active`.
Restricciones: `UNIQUE(cooperativa_id, bus_number)` (incluye inactivos), `UNIQUE(plate)` global, `UNIQUE(bus_id, seat_number)`, y `CHECK` de rangos (número 1–999, año ≥ 2000, capacidad por tipo, primer piso coherente, estado y piso válidos). Las validaciones de aplicación se repiten en DB porque la integridad es un requisito de dominio.
*Alternativa descartada:* dos booleanos `activo`/`en_servicio` por permitir el estado inválido `activo=false` + `en_servicio=true`; un enum único lo hace irrepresentable. `seat_count` se mantiene como columna (no se cuenta cada vez) y se sincroniza en el mismo servicio que modifica `bus_seats`.

**2. Piso por asiento calculado al generar, no por el cliente.**
`floor` se deriva de `first_floor_seat_count`: asientos `1..F` en piso 1 y `F+1..N` en piso 2 (todo en piso 1 para `ESTANDAR`). El croquis se arma en frontend desde la lista de asientos (agrupar por piso, 4 columnas con pasillo central, última fila incompleta); el backend no almacena coordenadas, así los inactivos conservan posición por su número.

**3. `BusService` con `BusSeatSynchronizer` interno.**
Una función dedicada recibe la estructura actual y la nueva (`N`, `F`, tipo) y devuelve el plan: asientos a actualizar de piso, a crear y a eliminar. El servicio valida el mínimo de 10 activos sobre el resultado proyectado y aplica todo en una transacción. Se usa tanto en la creación (plan desde cero) como en la edición, evitando dos implementaciones de la regla "retener estado, cambiar piso".
*Alternativa descartada:* borrar y regenerar todos los asientos al cambiar la estructura (perdería el estado inactivo y rompería futuras FKs desde reservas).

**4. Guard ampliado en lugar de consultar tablas inexistentes.**
Se agregan al Protocol: `bus_has_trip_history(bus_id) -> bool` (bloqueo estructural), `get_bus_deactivation_impact(bus_id)` (turno en curso, turnos futuros y reservas afectadas) y `seat_has_active_reservations(bus_id, seat_number)`. `NoopTripReservationGuard` devuelve falso/cero. Se inyecta con `Depends` y se pasa al servicio, igual que en `CooperativaFareService`. Cuando exista Turnos se sustituye la implementación, sin cambios de firma ni de servicios.
Dado que el modal de desactivación debe mostrar el impacto, el router expone `GET /buses/{id}/impacto-desactivacion`, que el frontend consulta antes de confirmar; con el Noop siempre responde cero.

**5. Endpoints bajo `/api/v1/buses`.**
`GET /buses` (listado con `search`, `status`, `bus_type`, paginación), `GET /buses/{id}`, `POST /buses`, `POST /buses/lote`, `PUT /buses/{id}`, `PATCH /buses/{id}/estado` (alternar servicio/reposo, desactivar, reactivar con estado destino), `GET /buses/{id}/asientos`, `PATCH /buses/{id}/asientos/{seat_number}` (activar/desactivar) y el endpoint de impacto. Lecturas con `require_role` + `require_cooperativa_member`; escrituras con `require_role` + `require_active_cooperativa`. El `cooperativa_id` siempre sale de `current_user`; el servicio verifica además que el bus pertenezca a esa cooperativa y responde 403 (no 404) para recursos ajenos, como en rutas y tarifas. DTOs separados: `BusCreate`, `BusBatchCreate`, `BusUpdate`, `BusStatusUpdate`, `BusResponse`, `BusSeatResponse`, `BusSeatStatusUpdate`.

**6. Lote atómico con validación completa previa.**
`BusBatchCreate` contiene la lista de filas ya editadas (la "tabla rápida" y el autocompletado de secuencia son solo de interfaz). El servicio valida todas las filas (formato, rangos, duplicados internos, conflictos contra la DB en una única consulta por número y por placa) y devuelve los errores indexados por fila; solo si no hay errores inserta buses y asientos en una transacción. Ante `IntegrityError` por una carrera con otra sesión se hace rollback y se mapea al mismo formato de error por fila. Se comparte un `operation_id` entre los eventos de éxito; un lote fallido registra un único evento de rechazo/fallo mediante `record_after_rollback`.

**7. Concurrencia.**
Las operaciones de edición, cambio de estado y de asientos toman el bus con `SELECT ... FOR UPDATE` (patrón ya usado en tarifas) para serializar cambios de estructura frente a futuras asignaciones de turnos; la unicidad final se apoya en los índices únicos.

**8. Auditoría.**
Módulo `BUSES`, entidades `BUS` y `BUS_SEAT`, con valores anterior y nuevo serializados (snapshot JSON sin datos sensibles) y, al eliminar asientos por reducción, la lista de números y estados eliminados. Se mantienen los valores de resultado ya usados en el código (`SUCCESS`, `REJECTED`, `ERROR`), que corresponden a EXITOSA/RECHAZADA/ERROR de la especificación, para no dividir el esquema de auditoría. Los intentos rechazados usan `record_after_rollback`.

**9. Frontend.**
`BusesView` (listado con búsqueda y filtros, estado vacío y bloqueo «Cooperativa desactivada»), `BusFormDialog` (individual y edición, con estructura en solo lectura cuando está bloqueada), `BusBatchDialog` (parámetros base + tabla editable, errores por fila), `BusStatusDialog` (reposo/servicio, desactivar con impacto, reactivar eligiendo estado) y `BusSeatMapDialog` (croquis por piso). Capa: componente → `useBuses`/`useBusBatch`/`useBusSeats` y `buses.store.ts` → `buses.service.ts`. Se reutilizan los componentes shadcn-vue ya presentes (Dialog, Table, Select, Badge, Button, Input) y `useFormValidation`; validadores de formato y rangos en `lib/bus-validators.ts` espejando al backend, que sigue siendo la fuente de verdad. El router apunta `buses` a `BusesView` y el placeholder deja de aplicar a esta ruta.

**10. Validadores compartidos en backend.**
`core/buses.py` concentra constantes con nombre (`MIN_BUS_NUMBER`, `MAX_BUS_NUMBER`, `MAX_BATCH_SIZE`, `MIN_ACTIVE_SEATS`, rangos por tipo, patrón de placa, año mínimo) y funciones de normalización/validación, a imagen de `core/pricing.py`, para evitar números mágicos y duplicar reglas entre schemas y servicio.

## Risks / Trade-offs

- [Guard provisional puede dar falsa sensación de seguridad] → El Noop está documentado, cubierto por tests con un guard simulado y la sección "Integración futura" del requisito obliga a sustituirlo antes de habilitar asociaciones reales.
- [Carreras entre lote/alta y unicidad] → Índices únicos como respaldo y mapeo de `IntegrityError` a errores de campo, no a 500.
- [Reducir capacidad elimina asientos] → Permitido solo sin historial y con auditoría del detalle eliminado; con historial queda bloqueado en backend.
- [Placa única global puede bloquear el registro cuando una placa quedó en un bus inactivo de otra cooperativa] → Es el comportamiento especificado; el mensaje indica solo que ya está registrada, sin exponer datos de la otra cooperativa.
- [Frontend y backend duplican reglas] → Contrato cubierto por tests en ambos lados; el backend rechaza siempre.
- [La baja con turnos futuros solo se implementa como contrato] → Hasta el Submódulo 08 el modal muestra impacto cero; los CA marcados como pendientes quedan sin prueba manual.

## Migration Plan

1. Migración Alembic nueva encadenada tras `d6b1e5f2a3c4`: crea `buses`, `bus_seats`, constraints e índices. No migra datos existentes.
2. Despliegue: aplicar migración y publicar backend y frontend juntos (el menú ya existe).
3. Rollback: `alembic downgrade` elimina ambas tablas; no hay dependencias entrantes en este cambio.
