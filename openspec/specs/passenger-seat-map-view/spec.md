# Passenger Seat Map View Specification

## Purpose

Permite a los pasajeros ver, en modo solo lectura, el croquis de asientos de un turno por piso y con el estado de cada asiento, sin exponer información interna de bloqueos.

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
La interfaz SHALL representar `DISPONIBLE` en verde suave, `RESERVADO` en rojo suave, `VENDIDO` en gris neutro con etiqueta «Confirmado» y `BLOQUEADO` atenuado con etiqueta «No disponible», usando tokens semánticos del tema compatibles con modo claro y oscuro.

#### Scenario: Estados diferenciados
- **WHEN** el turno tiene asientos en distintos estados
- **THEN** cada asiento se distingue visualmente según su estado y la leyenda lo explica

### Requirement: Croquis de solo visualización
En este alcance el croquis SHALL ser solo de visualización: no permite seleccionar asientos, no muestra resumen de selección ni habilita el paso «Ocupantes y confirmación».

#### Scenario: Sin selección interactiva
- **WHEN** el usuario hace clic sobre un asiento del croquis
- **THEN** no se selecciona ni se habilita el avance al paso «Ocupantes y confirmación»
