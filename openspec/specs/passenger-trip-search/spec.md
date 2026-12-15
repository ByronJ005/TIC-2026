# Passenger Trip Search Specification

## Purpose

Permite a los pasajeros buscar turnos disponibles por origen, destino y fecha, ver su tarifa efectiva, filtrarlos por cooperativa y consultar el detalle del turno con sus paradas intermedias.

## Requirements

### Requirement: Catálogo público de localidades
El sistema SHALL exponer sin autenticación el catálogo completo de localidades para alimentar los selectores de origen y destino.

#### Scenario: Carga del catálogo
- **WHEN** se solicita el catálogo de localidades sin credenciales
- **THEN** el sistema retorna todas las localidades disponibles

### Requirement: Validación de criterios de búsqueda
La búsqueda de turnos SHALL exigir origen, destino y fecha, con origen distinto de destino y fecha no anterior a la fecha actual en hora de Ecuador; el frontend SHALL impedir el envío inválido y el backend SHALL rechazarlo con HTTP 422.

#### Scenario: Criterios inválidos
- **WHEN** el usuario omite un campo, elige el mismo origen y destino, o una fecha pasada
- **THEN** no se ejecuta la búsqueda y se muestra un mensaje sobre la regla incumplida

#### Scenario: Estado inicial sin búsqueda
- **WHEN** el usuario entra a la pestaña «Reservar» sin provenir de una frecuencia
- **THEN** no se muestran resultados hasta que ingrese criterios válidos y pulse «Buscar»

### Requirement: Elegibilidad y orden de los turnos buscados
La búsqueda SHALL comparar exactamente el origen y destino de la ruta del turno y retornar solo turnos con estado efectivo `PROGRAMADO`, bus asignado, cooperativa activa, ruta activa y no suspendida, fecha local igual a la consultada y venta en línea abierta, en orden cronológico ascendente de salida.

#### Scenario: Turnos elegibles ordenados
- **WHEN** existen turnos elegibles de varias cooperativas para el origen, destino y fecha consultados
- **THEN** el sistema los retorna ordenados por hora de salida ascendente

#### Scenario: Turnos no elegibles excluidos
- **WHEN** existen turnos sin bus, cancelados, fuera de la ventana de venta en línea, de ruta suspendida o inactiva, o de cooperativa inactiva
- **THEN** no aparecen en los resultados

#### Scenario: Parada intermedia no coincide
- **WHEN** el destino buscado es solo una parada intermedia de la ruta de un turno
- **THEN** ese turno no se retorna

### Requirement: Datos reales y tarifa efectiva del turno
Cada resultado SHALL mostrar cooperativa con etiqueta distintiva, horas de salida y llegada estimada, duración, distancia, origen y destino, unidad, tipo de bus, marca si existe, categoría `NORMAL` o `VIP`, asientos libres sobre total, tarifa referencial y precio efectivo calculado como precio base más el recargo porcentual del turno, redondeado al múltiplo de `0.05`; sin precio base SHALL mostrar «Tarifa por confirmar».

#### Scenario: Turno con recargo
- **WHEN** el turno tiene recargo porcentual vigente
- **THEN** el precio efectivo es el precio base incrementado por el recargo y redondeado al múltiplo de `0.05`

#### Scenario: Ruta sin precio
- **WHEN** la ruta del turno no tiene precio configurado
- **THEN** se muestra «Tarifa por confirmar» en lugar del precio

### Requirement: Filtro por cooperativa, turnos agotados y estado vacío
La interfaz SHALL ofrecer un filtro rápido por cooperativa sobre los resultados, SHALL mostrar los turnos sin asientos disponibles deshabilitados con la etiqueta «Agotado» y el botón «Seleccionar asientos» inhabilitado, y SHALL mostrar un mensaje claro cuando no existan coincidencias.

#### Scenario: Filtro por operadora
- **WHEN** el usuario selecciona una cooperativa en el filtro
- **THEN** la lista muestra solo los turnos de esa cooperativa

#### Scenario: Turno agotado
- **WHEN** un turno elegible no tiene asientos disponibles
- **THEN** se muestra deshabilitado con la etiqueta «Agotado»

#### Scenario: Sin coincidencias
- **WHEN** ningún turno cumple los criterios consultados
- **THEN** se muestra un mensaje indicando que no se encontraron turnos para el origen, destino y fecha

### Requirement: Detalle de turno con paradas intermedias
El sistema SHALL exponer sin autenticación el detalle de un turno elegible y la interfaz SHALL abrirlo en un modal con origen, destino, salida y llegada estimada, duración, distancia, cooperativa, unidad, tarifa y las paradas intermedias en orden, o «Ruta directa (sin paradas intermedias)» si no tiene, con el botón «Seleccionar asientos».

#### Scenario: Ruta con paradas
- **WHEN** el usuario abre el detalle de un turno cuya ruta tiene paradas intermedias
- **THEN** el modal lista las ciudades intermedias en el orden de la ruta

#### Scenario: Ruta directa
- **WHEN** la ruta del turno no tiene paradas intermedias
- **THEN** el modal muestra «Ruta directa (sin paradas intermedias)»

#### Scenario: Seleccionar asientos desde el detalle
- **WHEN** el usuario pulsa «Seleccionar asientos» en un turno con disponibilidad
- **THEN** se cierra el modal y se avanza al paso «Asientos» de ese turno; en un turno agotado el botón permanece deshabilitado
