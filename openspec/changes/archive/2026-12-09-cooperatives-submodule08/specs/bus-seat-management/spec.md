# Spec Delta

## ADDED Requirements

### Requirement: Sincronización de asientos del bus con turnos futuros
Al activar o desactivar un asiento desde «Gestionar asientos», el sistema SHALL reflejar el cambio en los inventarios de los turnos futuros del bus: al desactivar, los asientos `DISPONIBLE` o con bloqueo `MANUAL` pasan a `BLOQUEADO` con origen `ASIENTO_INACTIVO_BUS` (impidiendo desbloquearlos desde el turno mientras sigan inactivos en el bus); al reactivar en el bus, regresan a `DISPONIBLE` los bloqueos de origen `ASIENTO_INACTIVO_BUS`. El bus MUST seguir respetando el mínimo de 10 asientos activos.

#### Scenario: Desactivar un asiento con turnos futuros
- **WHEN** el administrador desactiva un asiento de un bus que tiene turnos futuros con ese asiento `DISPONIBLE` o con bloqueo `MANUAL`
- **THEN** ese asiento pasa a `BLOQUEADO` (`ASIENTO_INACTIVO_BUS`) en esos turnos, no puede desbloquearse desde el turno y se audita la sincronización

#### Scenario: Reactivar el asiento
- **WHEN** el administrador reactiva el asiento en el bus
- **THEN** regresa a `DISPONIBLE` en esos turnos sin alterar otros asientos que mantengan bloqueo `MANUAL`
