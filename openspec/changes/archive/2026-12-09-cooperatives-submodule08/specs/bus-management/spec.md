# Spec Delta

## MODIFIED Requirements

### Requirement: Enlace con turnos y reservas mediante guard
El backend SHALL consultar `TripReservationGuard` antes de cambiar la estructura de un bus (historial) y antes de desactivarlo (turnos en curso y futuros). Con el módulo de Turnos disponible, el guard MUST informar el historial, el turno en curso y los turnos futuros reales del bus usando el estado efectivo; la parte de Reservas MUST seguir informando ausencia de asociaciones y no bloquear hasta que exista ese módulo.

#### Scenario: Guard por defecto
- **WHEN** se desactiva o reestructura un bus que nunca ha tenido turnos ni reservas
- **THEN** el guard no reporta asociaciones y la operación continúa

#### Scenario: Guard con turno en curso
- **WHEN** el guard reporta un turno en curso del bus al intentar desactivarlo
- **THEN** el sistema impide la baja normal y ofrece la baja de emergencia

#### Scenario: Guard con turnos futuros
- **WHEN** el guard reporta turnos futuros afectados al desactivar el bus
- **THEN** el modal informa el número de turnos y reservas afectados y, al confirmar, el bus pasa a `INACTIVO`, los turnos pasan a `PENDIENTE_REPROGRAMACION` y se abre «Turnos afectados»

#### Scenario: Estructura bloqueada por turno histórico
- **WHEN** el bus tiene cualquier turno en cualquier estado, incluso cancelado o finalizado, y se intenta cambiar su estructura
- **THEN** el guard reporta historial y el backend rechaza el cambio

## ADDED Requirements

### Requirement: Baja de emergencia de un bus con turno en curso
El sistema SHALL ofrecer en «Buses» la baja de emergencia cuando el bus tenga un turno en curso, con motivo obligatorio y confirmación explícita escribiendo `CONFIRMAR`, aplicando los efectos definidos para las contingencias de turnos en una única transacción y auditando la acción bajo `TURNOS`.

#### Scenario: Ofrecer la baja de emergencia
- **WHEN** el administrador intenta desactivar un bus con un turno en curso
- **THEN** la interfaz muestra la opción de baja de emergencia con campo de motivo y confirmación `CONFIRMAR`
