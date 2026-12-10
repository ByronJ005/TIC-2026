# trip-lifecycle Specification

## Purpose

Gobierna el ciclo de vida de los turnos mediante una máquina de estados con estado efectivo por reloj, expone las ventanas de venta y pago derivadas y permite cancelar turnos individualmente o en lote.

## Requirements

### Requirement: Estados y transiciones del turno
El sistema SHALL manejar los estados `PENDIENTE_BUS`, `PROGRAMADO`, `EN_CURSO`, `FINALIZADO`, `PENDIENTE_REPROGRAMACION`, `INTERRUMPIDO` y `CANCELADO`, siendo `FINALIZADO`, `INTERRUMPIDO` y `CANCELADO` finales e inmutables. Solo MUST permitir las transiciones: `PENDIENTE_BUS → PROGRAMADO | CANCELADO`; `PROGRAMADO → PENDIENTE_BUS | EN_CURSO | PENDIENTE_REPROGRAMACION | CANCELADO`; `PENDIENTE_REPROGRAMACION → PROGRAMADO | CANCELADO`; `EN_CURSO → FINALIZADO | INTERRUMPIDO`.

#### Scenario: Transición inválida
- **WHEN** se intenta una transición no permitida, como reabrir un turno `CANCELADO`
- **THEN** el backend rechaza la operación y el turno conserva su estado

### Requirement: Estado efectivo por reloj
El sistema SHALL calcular el estado efectivo en hora de Ecuador sobre los turnos `PROGRAMADO` o `EN_CURSO`: `salida <= ahora < llegada estimada` es `EN_CURSO` y `ahora >= llegada estimada` es `FINALIZADO`, sin acción manual ni escrituras en consultas. El reloj MUST NOT sobrescribir `INTERRUMPIDO`, `CANCELADO`, `PENDIENTE_BUS` ni `PENDIENTE_REPROGRAMACION`. Toda regla, validación y consulta MUST usar el estado efectivo.

#### Scenario: Turno en curso y finalizado
- **WHEN** un turno `PROGRAMADO` que sale a las `08:00` y llega a las `10:00` se consulta a las `08:30` y luego a las `10:00`
- **THEN** se muestra `EN_CURSO` y después `FINALIZADO` sin intervención manual

#### Scenario: Regla sobre estado guardado obsoleto
- **WHEN** un turno guardado como `PROGRAMADO` ya salió y se intenta editarlo, bloquear un asiento o dar de baja normal a su bus
- **THEN** el sistema lo trata como `EN_CURSO` y rechaza o redirige la operación según corresponda

### Requirement: Expiración de turnos pendientes vencidos
Un servicio idempotente `expire_overdue_pending_trips()` ejecutado cada 5 minutos SHALL pasar a `CANCELADO` los turnos `PENDIENTE_BUS` (`SIN_BUS_ASIGNADO`) y `PENDIENTE_REPROGRAMACION` (`VENCIDO_SIN_REPROGRAMAR`) cuya salida ya pasó, con auditoría del usuario `SISTEMA` y notificación por el guard cuando existan reservas. Antes de ejecutarse, las consultas MUST mostrarlos como `CANCELADO` efectivo y bloquear escrituras sobre ellos.

#### Scenario: Pendiente sin bus vencido
- **WHEN** un turno `PENDIENTE_BUS` supera su hora de salida y se ejecuta la expiración
- **THEN** pasa a `CANCELADO` con motivo `SIN_BUS_ASIGNADO` y auditoría de `SISTEMA`

#### Scenario: Ejecución repetida
- **WHEN** la expiración se ejecuta dos veces sobre los mismos turnos
- **THEN** la segunda ejecución no duplica auditorías ni notificaciones

### Requirement: Cierres de venta y de pago derivados
El sistema SHALL exponer, sin almacenarlos como estados, las ventanas de venta con constantes técnicas fijas: reserva/venta en línea hasta `salida − 30 min` inclusive (`<=`), plazo de pago en ventanilla para reservas previas hasta `salida − 10 min` (conservando el asiento `RESERVADO` durante ese lapso), TTL mínimo de reserva de 5 minutos (después de `salida − 15 min`, solo venta directa en ventanilla) y liberación de reservas impagas desde `salida − 10 min` para venta directa en ventanilla hasta la hora de salida (`ahora < salida`). Solo un turno con estado efectivo `PROGRAMADO`, con bus y con asientos `DISPONIBLE` MUST admitir venta o reserva.

#### Scenario: Ventana de venta
- **WHEN** un turno `PROGRAMADO` se consulta hasta `salida − 30 min` inclusive y luego superado ese límite
- **THEN** hasta `salida − 30 min` la venta en línea está habilitada y después figura cerrada, manteniendo la ventanilla abierta con cierre de pago en `salida − 10 min`

#### Scenario: Cerca del cierre de pago
- **WHEN** quedan menos de 5 minutos hasta el cierre de pago (`salida − 10 min`)
- **THEN** solo se admite venta directa con cobro inmediato en ventanilla hasta la salida (y tras el cierre de pago las reservas impagas se liberan para venta presencial directa)

#### Scenario: Asientos agotados
- **WHEN** un turno `PROGRAMADO` ya no tiene asientos `DISPONIBLE`
- **THEN** los canales en línea y ventanilla figuran cerrados aunque no haya llegado el cierre

#### Scenario: Turno no vendible
- **WHEN** el turno está `PENDIENTE_BUS`, `PENDIENTE_REPROGRAMACION`, `INTERRUMPIDO`, `CANCELADO` o `FINALIZADO`
- **THEN** no admite ventas ni reservas

### Requirement: Cancelación de turnos
El sistema SHALL permitir cancelar turnos en estado efectivo `PENDIENTE_BUS`, `PROGRAMADO` o `PENDIENTE_REPROGRAMACION` con motivo obligatorio de 5 a 200 caracteres y confirmación, informando las reservas afectadas, sin eliminación física, individualmente o en lote con validación y resultado por turno. Un turno `EN_CURSO` MUST NOT cancelarse (requiere interrupción) y los estados finales MUST NOT modificarse.

#### Scenario: Cancelar un turno programado
- **WHEN** el administrador cancela un turno `PROGRAMADO` que no ha salido con motivo y confirma el aviso de reservas
- **THEN** pasa a `CANCELADO`, conserva su información e inventario, impide nuevas ventas y se registra en auditoría

#### Scenario: Cancelar en curso o finalizado
- **WHEN** el administrador intenta cancelar un turno `EN_CURSO` o `FINALIZADO`
- **THEN** el sistema rechaza la operación; para uno en curso indica que debe registrarse una interrupción

#### Scenario: Cancelación en lote parcial
- **WHEN** el administrador cancela en lote turnos `PROGRAMADO`, `EN_CURSO` y `FINALIZADO`
- **THEN** solo se cancela el `PROGRAMADO` y los demás se informan con su motivo bajo un mismo lote de auditoría

### Requirement: Parámetros técnicos fijos del módulo
El sistema SHALL mantener como constantes fijas del backend, sin interfaz de configuración: días de generación 1/30/15 (mín/máx/defecto), tope de 2.000 turnos por corrida, intervalo 10/120/5, `margen_minutos = 0`, `modo_continuidad = ADVERTENCIA`, cierre en línea 30, cierre de pago 10 (cumpliendo `30 >= 10 >= 0`), TTL mínimo 5, expiración cada 5 minutos y mínimo de 10 asientos operativos.

#### Scenario: Invariante de cierres
- **WHEN** se evalúan las constantes de cierre
- **THEN** `cierre_venta_online_minutos >= cierre_pago_minutos >= 0` se cumple
