# Bus Seat Management Specification

## Purpose

Permite al Administrador de Cooperativa consultar el croquis por piso de los asientos de cada bus y activarlos o desactivarlos, garantizando un mínimo de asientos activos y la coherencia con los cambios de estructura del bus.

## Requirements

### Requirement: Acceso y pertenencia en gestión de asientos
El sistema SHALL aplicar a los asientos las mismas reglas de rol, pertenencia a la cooperativa y cooperativa desactivada de la gestión de buses. Consultar o modificar asientos de un bus de otra cooperativa MUST responder HTTP 403.

#### Scenario: Asientos de otra cooperativa
- **WHEN** un `ADMIN_COOPERATIVA` intenta consultar o modificar asientos de un bus de otra cooperativa
- **THEN** el sistema responde HTTP 403

#### Scenario: Escritura con cooperativa desactivada
- **WHEN** el administrador de una cooperativa desactivada intenta cambiar el estado de un asiento
- **THEN** el sistema responde HTTP 403 y conserva el estado

### Requirement: Generación automática de asientos
Al crear un bus, el sistema SHALL generar automáticamente sus asientos con numeración secuencial única de 1 hasta la capacidad, todos en estado `Activo`, con su piso asignado: la numeración empieza en el primer piso y continúa en el segundo.

#### Scenario: Asientos de un bus de dos pisos
- **WHEN** se crea un bus de dos pisos con capacidad y primer piso válidos
- **THEN** los primeros asientos, según la cantidad del primer piso, pertenecen al piso 1 y el resto al piso 2, todos activos

#### Scenario: Asientos de un bus estándar
- **WHEN** se crea un bus estándar
- **THEN** todos sus asientos pertenecen a un único piso y están activos

### Requirement: Croquis de asientos por piso
La acción «Gestionar asientos» SHALL mostrar el croquis por piso con dos asientos a cada lado del pasillo por fila y una última fila incompleta si corresponde, con número, estado y contador de asientos activos sobre el total. Los asientos inactivos MUST conservar su número y posición. El sistema MUST NOT permitir editar el número ni otros atributos del asiento.

#### Scenario: Ver croquis
- **WHEN** el administrador abre «Gestionar asientos» de un bus propio
- **THEN** el sistema muestra el croquis por piso, el estado de cada asiento y el contador de activos sobre el total, sin controles de edición de número ni de capacidad

### Requirement: Activar y desactivar asientos individuales
El sistema SHALL permitir activar o desactivar un asiento que no tenga reservas activas, conservando su número y posición, y actualizando el contador de activos.

#### Scenario: Desactivar y reactivar un asiento
- **WHEN** el administrador desactiva un asiento sin reservas activas y luego lo reactiva
- **THEN** el sistema persiste cada cambio, actualiza el contador y registra cada acción en auditoría

### Requirement: Mínimo de asientos activos
Todo bus SHALL mantener al menos 10 asientos activos. El sistema MUST impedir, en interfaz y backend, desactivar un asiento si el bus quedaría con menos de 10 activos, y MUST recomendar dar de baja el bus por completo si se requiere inhabilitar más.

#### Scenario: Desactivar bajo el mínimo
- **WHEN** el administrador intenta desactivar un asiento de un bus con exactamente 10 asientos activos
- **THEN** el sistema impide el cambio, mantiene los 10 activos y muestra un mensaje que indica el mínimo y recomienda desactivar el bus

### Requirement: Sincronización de asientos al cambiar la estructura
Al modificar tipo, capacidad o distribución por piso desde «Editar bus», el sistema SHALL conservar el estado de los asientos retenidos (`1..min(N,M)`) y actualizar solo su piso, crear los nuevos asientos activos si la capacidad aumenta y eliminar los excedentes del final si disminuye. El cambio MUST rechazarse si el bus quedaría con menos de 10 asientos activos.

#### Scenario: Cambiar la distribución por piso
- **WHEN** el administrador modifica la cantidad del primer piso sin cambiar la capacidad
- **THEN** los asientos conservan su estado `Activo` o `Inactivo` y solo cambia el piso de los afectados

#### Scenario: Aumentar la capacidad
- **WHEN** el administrador aumenta la capacidad de un bus sin historial de turnos ni reservas
- **THEN** el sistema conserva los asientos existentes y crea los nuevos como activos

#### Scenario: Reducir la capacidad
- **WHEN** el administrador reduce la capacidad y el bus conserva al menos 10 asientos activos
- **THEN** el sistema elimina los asientos excedentes del final y conserva el número y estado anterior de los eliminados en auditoría

#### Scenario: Reducción bajo el mínimo
- **WHEN** la reducción dejaría menos de 10 asientos activos
- **THEN** el sistema rechaza el cambio sin modificar los asientos

#### Scenario: Estructura bloqueada por historial
- **WHEN** el bus ha tenido algún turno o reserva y se intenta cambiar su estructura
- **THEN** el backend rechaza el cambio y los asientos no se modifican

### Requirement: Auditoría de asientos
El sistema SHALL auditar bajo el módulo `BUSES` toda activación o desactivación de asientos y todo ajuste de estructura que agregue, elimine o reasigne piso a asientos, con usuario, rol, cooperativa, fecha y hora, acción, entidad, resultado y valores anterior y nuevo, incluidos los intentos rechazados y fallidos.

#### Scenario: Intento rechazado
- **WHEN** se rechaza un cambio de asientos por el mínimo de activos o por permisos
- **THEN** el sistema registra un evento de auditoría con resultado rechazado y el motivo

### Requirement: Sincronización de asientos del bus con turnos futuros
Al activar o desactivar un asiento desde «Gestionar asientos», el sistema SHALL reflejar el cambio en los inventarios de los turnos futuros del bus: al desactivar, los asientos `DISPONIBLE` o con bloqueo `MANUAL` pasan a `BLOQUEADO` con origen `ASIENTO_INACTIVO_BUS` (impidiendo desbloquearlos desde el turno mientras sigan inactivos en el bus); al reactivar en el bus, regresan a `DISPONIBLE` los bloqueos de origen `ASIENTO_INACTIVO_BUS`. El bus MUST seguir respetando el mínimo de 10 asientos activos.

#### Scenario: Desactivar un asiento con turnos futuros
- **WHEN** el administrador desactiva un asiento de un bus que tiene turnos futuros con ese asiento `DISPONIBLE` o con bloqueo `MANUAL`
- **THEN** ese asiento pasa a `BLOQUEADO` (`ASIENTO_INACTIVO_BUS`) en esos turnos, no puede desbloquearse desde el turno y se audita la sincronización

#### Scenario: Reactivar el asiento
- **WHEN** el administrador reactiva el asiento en el bus
- **THEN** regresa a `DISPONIBLE` en esos turnos sin alterar otros asientos que mantengan bloqueo `MANUAL`
