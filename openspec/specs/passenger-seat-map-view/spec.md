# Passenger Seat Map View Specification

## Purpose

Permite a los pasajeros visualizar e interactuar con el croquis de asientos de un turno por piso, con el estado de cada asiento en tiempo real y selección previa al registro de reserva, sin exponer información interna de bloqueos.

## Requirements

### Requirement: Consulta pública del croquis de asientos de un turno
El sistema SHALL exponer sin autenticación el croquis de asientos de un turno elegible con número, piso y estado de cada asiento y contadores, mostrando los asientos `BLOQUEADO` como no disponibles sin motivo ni origen del bloqueo.

#### Scenario: Croquis de turno elegible
- **WHEN** se consulta el croquis de un turno elegible
- **THEN** el sistema retorna los asientos con piso y estado, sin motivo ni origen de bloqueo

#### Scenario: Turno inexistente o no elegible
- **WHEN** se consulta el croquis de un turno inexistente, sin bus o no elegible para venta pública
- **THEN** el sistema responde con un error de recurso no encontrado

### Requirement: Paso Asientos con encabezado, leyenda y croquis por piso
Al seleccionar asientos, la interfaz SHALL avanzar al paso «Asientos» mostrando un resumen del turno (cooperativa, unidad, tipo de bus, origen y destino, salida, duración, tarifa efectiva y categoría), una leyenda de estados y el croquis por piso (un piso para `ESTANDAR`, dos para `DOBLE_PISO`) con el botón «Volver a salidas».

#### Scenario: Bus de un piso y de dos pisos
- **WHEN** el usuario entra al paso «Asientos» de un turno
- **THEN** se muestra un croquis de un piso para bus `ESTANDAR` o de dos pisos para `DOBLE_PISO`

#### Scenario: Volver a salidas
- **WHEN** el usuario pulsa «Volver a salidas» o el paso «Salidas» del breadcrumb
- **THEN** retorna a los resultados de búsqueda previos sin perder los criterios

### Requirement: Estados visuales de los asientos
La interfaz SHALL representar `DISPONIBLE` en verde suave, `Seleccionado` en color primario destacado, `RESERVADO` en rojo suave diferenciado de los confirmados, `VENDIDO` en gris neutro con etiqueta «Confirmado» y `BLOQUEADO` atenuado con etiqueta «No disponible», usando tokens semánticos del tema compatibles con modo claro y oscuro.

#### Scenario: Estados diferenciados
- **WHEN** el turno tiene asientos en distintos estados y el usuario selecciona al menos un asiento disponible
- **THEN** cada asiento se distingue visualmente según su estado (`Disponible`, `Seleccionado`, `Reservado`, `Confirmado`, `No disponible`) y la leyenda explica cada uno

### Requirement: Selección interactiva de asientos y panel lateral de resumen
En el paso «Asientos», la interfaz SHALL permitir seleccionar y deseleccionar entre `1` y `6` asientos en estado `DISPONIBLE` sin bloquearlos previamente, mostrando un panel lateral con los asientos elegidos, el aviso de que seleccionar no bloquea los asientos hasta registrar la reserva y el botón «Continuar a ocupantes» habilitado con al menos `1` asiento seleccionado.

#### Scenario: Selección de asientos y avance a ocupantes
- **GIVEN** un usuario en el paso «Asientos» de un turno con asientos en estado `DISPONIBLE`
- **WHEN** selecciona entre `1` y `6` asientos disponibles y pulsa «Continuar a ocupantes»
- **THEN** los asientos quedan resaltados como `Seleccionado`, aparecen en el panel lateral junto al aviso de no bloqueo previo y la interfaz avanza al paso «Ocupantes y confirmación»

#### Scenario: Límite máximo de seis asientos por transacción
- **GIVEN** un usuario con `6` asientos ya seleccionados en el paso «Asientos»
- **WHEN** intenta seleccionar un séptimo asiento disponible
- **THEN** el sistema impide agregarlo e informa que el máximo permitido es `6` asientos por transacción

### Requirement: Actualización en tiempo real del croquis mediante SSE
El croquis de asientos SHALL suscribirse al flujo SSE del turno para actualizar en tiempo real, sin recargar la página, cualquier asiento que cambie a `RESERVADO` o vuelva a `DISPONIBLE`, retirando automáticamente de la selección local los asientos que hayan sido tomados por otro usuario.

#### Scenario: Reflejo en tiempo real al confirmarse o expirar una reserva
- **GIVEN** un usuario visualizando el paso «Asientos» de un turno con suscripción SSE activa
- **WHEN** otro usuario registra una reserva sobre uno o más asientos del turno o una reserva vencida libera sus asientos
- **THEN** el croquis actualiza de inmediato el estado visual y los contadores sin recargar la página, y si algún asiento tomado estaba preseleccionado lo retira de la selección local informando al usuario
