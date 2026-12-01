# Proposal

## Why

El Administrador de Cooperativa ya gestiona rutas, precios y tarifas, pero el módulo **"Buses"** de su menú sigue siendo un placeholder. Sin flota ni asientos registrados no se pueden construir los submódulos posteriores (Turnos y Reservas), que necesitan buses con capacidad conocida y un mapa de asientos reservables. Este cambio implementa el Submódulo 07 de [submodule07.md](../../requirements/cooperatives/submodule07.md) (RF-17 y RF-18) y deja listos los puntos de enlace que Turnos consumirá después.

## What Changes

- **Gestión de buses (RF-17)** en `/dashboard/buses`, exclusiva de `ADMIN_COOPERATIVA` y acotada a su cooperativa:
  - Alta individual y **alta por lote** (1–30 buses) mediante tabla rápida editable, en una única transacción atómica.
  - Campos: número de bus (1–999, único por cooperativa), placa ecuatoriana `^[A-Z]{3}-\d{3,4}$` (normalizada y única global), tipo (`ESTANDAR` / `DOBLE_PISO`), capacidad (30–45 / 46–80), cantidad del primer piso para dos pisos, marca y año de fabricación (≥ 2000) opcionales.
  - Estado único `EN_SERVICIO` / `EN_REPOSO` / `INACTIVO`: todo bus nace `EN_SERVICIO`, se alterna con `EN_REPOSO`, se da de baja lógica y, al reactivar, el administrador elige el nuevo estado.
  - Edición en cualquier estado (incluido `INACTIVO`); tipo, capacidad y distribución por piso se editan solo desde «Editar bus» y se bloquean si el bus ha tenido cualquier turno o reserva.
  - Listado con búsqueda (número o placa) y filtros (estado y tipo), con capacidad "asientos activos / total".
  - Cooperativa desactivada: la interfaz solo muestra «Cooperativa desactivada»; el backend permite lectura propia y rechaza escrituras con HTTP 403.
- **Gestión de asientos (RF-18)**:
  - Los asientos `1..N` se generan automáticamente y activos al crear el bus, con su piso asignado.
  - Acción «Gestionar asientos» con croquis por piso (2 + 2 asientos por fila, última fila incompleta) y contador de activos; solo se activa/desactiva (sin editar atributos del asiento).
  - **Mínimo de 10 asientos activos** por bus (interfaz y backend), recomendando dar de baja el bus si se necesita inhabilitar más.
  - Al cambiar la estructura desde «Editar bus» (sin historial de turnos/reservas), los asientos retenidos conservan su estado y solo actualizan el piso; los nuevos nacen activos y los excedentes del final se eliminan, sin bajar de 10 activos.
- **Enlace documentado con Turnos y Reservas**: ampliación de `TripReservationGuard` para consultar asociaciones históricas, turnos en curso y turnos futuros afectados de un bus. La implementación por defecto (`Noop`) no encuentra nada y no bloquea; el comportamiento de `PENDIENTE_REPROGRAMACION` y «Turnos afectados» queda como integración pendiente del Submódulo 08.
- **Auditoría** bajo el módulo `BUSES` para altas, lotes, ediciones, cambios de estado y cambios de asientos, incluidos intentos rechazados y fallidos.
- El ítem **"Buses"** deja de ser placeholder y pasa a la vista real.

No hay cambios **BREAKING**.

## Capabilities

### New Capabilities
- `bus-management`: alta individual y por lote, edición, estados, listado con búsqueda/filtros, acceso por rol y cooperativa, bloqueo estructural por historial, enlace con el guard de turnos/reservas y auditoría de buses.
- `bus-seat-management`: generación automática de asientos, croquis por piso, activación/desactivación con mínimo de 10 activos, sincronización de asientos ante cambios de estructura y auditoría de asientos.

### Modified Capabilities
- `module-access-by-role`: el módulo "Buses" del `ADMIN_COOPERATIVA` deja de ser un módulo no construido y muestra la gestión real (los demás módulos pendientes siguen con vista de placeholder).

## Impact

- **Backend** (`backend/src`): nuevos modelos `Bus` y `BusSeat`, repositorios, servicios, schemas/DTOs, router `/api/v1/buses`, nuevas reglas en `core/permissions.py` si hacen falta, extensión de `services/trip_guard.py`, registro del router en `main.py` y una migración Alembic (restricciones únicas por número de bus y cooperativa, placa global, índices y checks).
- **Frontend** (`frontend/src`): vista `BusesView`, componentes de formulario, tabla rápida de lote, croquis de asientos y diálogos de confirmación (shadcn-vue, tokens Soft Pop, iconos `@lucide/vue`), `buses.service.ts`, store/composables y reemplazo del placeholder en el router.
- **Datos**: nuevas tablas y registros de auditoría; sin dependencias nuevas.
- **Tests**: unitarios de validadores, servicios, permisos (403 por rol, cooperativa ajena y cooperativa desactivada), atomicidad del lote, mínimo de asientos y bloqueo estructural; pruebas de componentes y stores del frontend.
- **Fuera de alcance**: turnos, horario de operación de la cooperativa, asignación de buses, reasignación de reservas y notificaciones a pasajeros (Submódulo 08 y Reservas).
