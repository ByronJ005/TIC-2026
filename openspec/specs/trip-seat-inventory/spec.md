# trip-seat-inventory Specification

## Purpose

Mantiene el inventario de asientos de cada turno como copia de los asientos del bus asignado, permitiendo bloquear y desbloquear asientos por turno y sincronizándolo con los cambios de asientos del bus.

## Requirements

### Requirement: Inventario de asientos por turno
Al asignar un bus a un turno, el sistema SHALL crear el inventario del turno copiando número y piso de los asientos del bus: los `Activos` nacen `DISPONIBLE` y los `Inactivos` nacen `BLOQUEADO` con origen `ASIENTO_INACTIVO_BUS`. Un turno `PENDIENTE_BUS` MUST NOT tener inventario. El estado de un asiento pertenece al turno, no al bus.

#### Scenario: Generar el inventario
- **WHEN** se asigna a un turno `PENDIENTE_BUS` un bus de 40 asientos con 2 asientos `Inactivos`
- **THEN** el turno queda con 40 asientos: 38 `DISPONIBLE` y 2 `BLOQUEADO` con origen `ASIENTO_INACTIVO_BUS`

#### Scenario: Turno sin bus
- **WHEN** se consulta el inventario de un turno `PENDIENTE_BUS`
- **THEN** el sistema informa que no tiene asientos

### Requirement: Estados de asiento del turno
Los asientos del turno SHALL tener los estados `DISPONIBLE`, `RESERVADO`, `VENDIDO` y `BLOQUEADO`. Ningún proceso de este submódulo MUST asignar `RESERVADO` ni `VENDIDO`. Un asiento `BLOQUEADO` MUST guardar motivo, origen (`MANUAL` o `ASIENTO_INACTIVO_BUS`), usuario y fecha.

#### Scenario: Estados reservados para Reservas
- **WHEN** se opera sobre asientos desde Turnos
- **THEN** ninguna operación cambia un asiento a `RESERVADO` o `VENDIDO`

### Requirement: Bloqueo y desbloqueo manual de asientos
El sistema SHALL permitir al administrador bloquear un asiento `DISPONIBLE` con motivo obligatorio de hasta 200 caracteres, y desbloquear uno `BLOQUEADO` de origen `MANUAL` únicamente si el asiento físico sigue `Activo` en el bus, solo en turnos con estado efectivo `PROGRAMADO`. Un asiento `RESERVADO` o `VENDIDO` MUST NOT bloquearse desde este módulo.

#### Scenario: Bloquear y desbloquear
- **WHEN** el administrador bloquea con motivo un asiento `DISPONIBLE` de un turno `PROGRAMADO` y luego lo desbloquea
- **THEN** el asiento pasa a `BLOQUEADO` y vuelve a `DISPONIBLE` solo en ese turno, y ambas acciones quedan en auditoría con su motivo

#### Scenario: Turno que ya salió
- **WHEN** el administrador intenta bloquear un asiento de un turno cuyo estado efectivo es `EN_CURSO`
- **THEN** el sistema rechaza la operación

### Requirement: Mínimo de asientos no bloqueados por turno
Todo turno SHALL conservar al menos 10 asientos no bloqueados. El sistema MUST impedir, en interfaz y backend, un bloqueo que deje el turno por debajo de ese mínimo.

#### Scenario: Bloqueo bajo el mínimo
- **WHEN** un turno tiene exactamente 10 asientos no bloqueados y el administrador intenta bloquear otro
- **THEN** el sistema impide el bloqueo y muestra el mínimo requerido

### Requirement: Sincronización con los asientos del bus
Al desactivar un asiento del bus, el sistema SHALL pasar a `BLOQUEADO` (origen `ASIENTO_INACTIVO_BUS`) los asientos correspondientes en sus turnos futuros tanto si estaban `DISPONIBLE` como si tenían bloqueo `MANUAL` (prevaleciendo la inhabilitación física del bus), e impedir su desbloqueo desde el turno mientras siga inactivo en el bus; al reactivarlo en el bus, SHALL devolver a `DISPONIBLE` los bloqueos de origen `ASIENTO_INACTIVO_BUS`. Con reservas futuras en ese asiento, el flujo definitivo queda pendiente de Reservas.

#### Scenario: Daño permanente de un asiento
- **WHEN** el administrador desactiva y luego reactiva en «Gestionar asientos» del bus un asiento que en turnos futuros estaba `DISPONIBLE` o tenía bloqueo `MANUAL`
- **THEN** al desactivarlo pasa a `BLOQUEADO` (`ASIENTO_INACTIVO_BUS`) y no puede desbloquearse desde el turno; al reactivarlo en el bus regresa a `DISPONIBLE`

### Requirement: Consulta y auditoría del inventario
El sistema SHALL mostrar el croquis por piso del turno con el estado de cada asiento (con contraste visual claro entre disponibles y bloqueados usando tokens semánticos del tema) y los contadores de disponibles, bloqueados, reservados y vendidos sobre el total, sin atributos editables por asiento, y MUST auditar bajo el módulo `TURNOS` todo bloqueo, desbloqueo y sincronización (con usuario o `SISTEMA`), turno, asiento, resultado, motivo y estados anterior y nuevo.

#### Scenario: Ver croquis del turno
- **WHEN** el administrador abre el inventario de un turno con bus
- **THEN** el sistema muestra el croquis por piso con estados y contadores sin controles para editar número de asiento
