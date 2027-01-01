# Passenger Reservation Creation Specification

## Purpose

Permite a los pasajeros autenticados registrar reservas de uno a seis asientos en turnos elegibles con datos de ocupantes, selección de tarifas, cálculo redondeado, control de concurrencia atómico, control de tráfico y notificación in-app.

## Requirements

### Requirement: Registro autenticado de reservas para pasajeros
El sistema SHALL permitir crear reservas únicamente a usuarios autenticados con rol `PASAJERO`, sin restringir la operación por `cooperativa_id` del usuario para compatibilidad con roles combinados.

#### Scenario: Pasajero con roles combinados crea reserva en otra cooperativa
- **GIVEN** un usuario autenticado que posee el rol `PASAJERO` junto a otro rol administrativo
- **WHEN** solicita crear una reserva en un turno elegible de cualquier cooperativa activa
- **THEN** el sistema procesa la reserva sin filtrar ni rechazar por pertenencia de cooperativa

#### Scenario: Solicitud sin autenticación
- **WHEN** un cliente no autenticado intenta registrar una reserva
- **THEN** el backend rechaza la solicitud con HTTP `401`

### Requirement: Límite de asientos y datos obligatorios de ocupantes
El sistema SHALL aceptar entre `1` y `6` asientos por transacción, ofreciendo autocompletado desde el perfil para el titular (con teléfono celular obligatorio de `10` dígitos numéricos), solicitando nombres, apellidos y documento (`CEDULA` o `PASAPORTE`) para cada acompañante, e impidiendo documentos duplicados dentro de la misma reserva.

#### Scenario: CA-168 Rechazo por límite excedido, teléfono faltante o documento duplicado
- **GIVEN** un usuario autenticado con rol `PASAJERO` en el flujo de creación de reserva
- **WHEN** intenta enviar más de `6` asientos, omite el teléfono obligatorio del titular o registra el mismo tipo y número de documento en más de un ocupante de la misma reserva
- **THEN** el sistema impide confirmar la operación y el backend rechaza la solicitud con HTTP `422` indicando la regla incumplida sin reservar asientos

### Requirement: Selección de tarifas por ocupante, avisos y redondeo congelado
El sistema SHALL ofrecer por cada ocupante la Tarifa Regular (`0%`), las Tarifas Preferenciales Nacionales (`50%`) y las tarifas activas de tipo `DESCUENTO` de la cooperativa del turno, mostrando recordatorio de documentación en ventanilla cuando la tarifa lo requiera, calculando cada boleto con redondeo hacia arriba al múltiplo de `$0.05` sin sumar tasas del terminal y congelando el monto en la reserva.

#### Scenario: CA-167 Registro exitoso con tarifas mixtas, avisos normativos y cálculo congelado
- **GIVEN** un turno elegible con precio configurado, asientos `DISPONIBLE`, tarifas preferenciales nacionales y tarifas activas de descuento de la cooperativa
- **WHEN** el pasajero completa los ocupantes asignando tarifa regular y al menos una tarifa con verificación requerida y confirma la reserva
- **THEN** el sistema muestra el aviso de documentación en ventanilla y la exclusión de tasas del terminal, calcula cada boleto redondeado hacia arriba al múltiplo de `$0.05`, persiste la reserva en estado `RESERVADA` con código único y monto congelado, marca los asientos como `RESERVADO` y crea una notificación in-app

#### Scenario: Bloqueo defensivo ante turno sin precio configurado
- **GIVEN** un turno sin precio efectivo configurado
- **WHEN** se intenta registrar una reserva sobre dicho turno por la API
- **THEN** el backend rechaza la solicitud con HTTP `422` sin reservar asientos

### Requirement: Concurrencia atómica y control de tráfico
Al registrar una reserva, el sistema SHALL aplicar control de tráfico por usuario (HTTP `429`), expirar reservas vencidas del turno, bloquear atómicamente los asientos solicitados en orden ascendente verificando elegibilidad del turno, ventana de venta en línea abierta y estado `DISPONIBLE`, y revertir completamente la transacción con HTTP `409` si algún asiento deja de estar disponible.

#### Scenario: CA-169 Conflicto de concurrencia y exceso de solicitudes
- **GIVEN** dos usuarios que intentan confirmar simultáneamente al menos un mismo asiento en estado `DISPONIBLE` y un usuario que excede el umbral de rate limiting
- **WHEN** envían sus solicitudes de registro de reserva
- **THEN** solo la primera transacción confirma y marca los asientos como `RESERVADO`, la segunda se revierte sin reserva parcial respondiendo HTTP `409` con los asientos en conflicto, y las solicitudes que superen el límite por ventana reciben HTTP `429`
