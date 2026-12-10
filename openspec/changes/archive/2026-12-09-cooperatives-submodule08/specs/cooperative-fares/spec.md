# Spec Delta

## MODIFIED Requirements

### Requirement: Notificación a pasajeros con reservas futuras al desactivar una tarifa
Al desactivar una tarifa propia de cooperativa (`is_active = false`), el sistema DEBE (SHALL) invocar el enlace documentado de reservas futuras para notificar (in-app y correo) a los pasajeros con reservas futuras vigentes (`RESERVADO` o `CONFIRMADO`) que seleccionaron dicha tarifa, sin cancelar sus reservas existentes. Si la tarifa es de tipo `RECARGO`, DEBE además limpiar su referencia en las frecuencias activas y en los turnos futuros que la usaban, de modo que operen con el precio general de la ruta, informando al administrador cuántas frecuencias y turnos quedaron sin recargo.

#### Scenario: CA-126 Desactivación de tarifa con reservas futuras (PENDIENTE)
- **GIVEN** una tarifa propia activa con pasajeros que tienen reservas futuras vigentes asociadas a ella
- **WHEN** el Administrador de Cooperativa confirma la desactivación de la tarifa
- **THEN** el sistema desactiva la tarifa, mantiene vigentes las reservas existentes y notifica a los pasajeros afectados mediante el enlace documentado

#### Scenario: Desactivar un recargo usado por frecuencias y turnos
- **GIVEN** una tarifa `RECARGO` referenciada por frecuencias activas y turnos futuros
- **WHEN** el Administrador de Cooperativa confirma su desactivación
- **THEN** las frecuencias activas y los turnos futuros quedan sin recargo, el generador deja de rechazarlas por tarifa inválida y se informa el número de frecuencias y turnos afectados

#### Scenario: Boletos ya emitidos
- **GIVEN** reservas o boletos ya emitidos con ese recargo
- **WHEN** se desactiva la tarifa
- **THEN** conservan su monto congelado
