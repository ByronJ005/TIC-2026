# Passenger Reservation Status Specification

## Purpose

Permite al pasajero visualizar el estado de sus reservas en el comprobante inmediato y en la pestaña Historial, recibir actualizaciones en tiempo real del croquis de asientos y liberar automáticamente reservas vencidas al cumplirse el plazo de pago.

## Requirements

### Requirement: Comprobante inmediato y consulta en pestaña Historial
Tras registrar una reserva, el sistema SHALL presentar el comprobante digital en estado `RESERVADA` con código único, desglose por ocupante, total a pagar, plazo límite en ventanilla (`10` minutos antes de la salida) y accesos rápidos al croquis actualizado y al historial; además SHALL listar en la pestaña «Historial» todas las reservas del usuario autenticado ordenadas de la más reciente a la más antigua en modo consulta.

#### Scenario: CA-170 Visualización en comprobante y en pestaña Historial
- **GIVEN** un pasajero autenticado que finaliza exitosamente el registro de una reserva
- **WHEN** visualiza la confirmación inmediata y luego navega a la pestaña «Historial»
- **THEN** el comprobante y el listado muestran la reserva en estado `RESERVADA` con su código único, turno, asientos, total y plazo límite de pago, sin controles de cancelación manual en este alcance

#### Scenario: Privacidad del historial de reservas
- **GIVEN** dos usuarios autenticados con reservas propias distintas
- **WHEN** uno de ellos consulta su historial de reservas por la API
- **THEN** el sistema retorna únicamente las reservas pertenecientes al usuario autenticado

### Requirement: Liberación automática de reservas vencidas
El sistema SHALL transicionar automáticamente a estado `EXPIRADA` toda reserva en estado `RESERVADA` cuyo `payment_closes_at` sea menor o igual a la hora actual mediante un proceso idempotente ejecutado periódicamente y bajo demanda, liberando sus asientos en estado `RESERVADO` de vuelta a `DISPONIBLE`, notificando en tiempo real al croquis del turno y creando una notificación in-app para el pasajero.

#### Scenario: CA-171 Expiración automática y liberación de asientos al vencer el plazo
- **GIVEN** una reserva en estado `RESERVADA` cuyos asientos figuran como `RESERVADO` y cuyo plazo límite de pago ha vencido sin confirmación en ventanilla
- **WHEN** se ejecuta la expiración periódica o una consulta bajo demanda del croquis, del historial o de creación de reserva
- **THEN** la reserva pasa a estado `EXPIRADA` en el historial, sus asientos vuelven a `DISPONIBLE` reflejándose en tiempo real en el croquis y el pasajero recibe una notificación in-app informando la expiración
