# Public Cooperative Directory Specification

## Purpose

Permite a cualquier visitante o usuario consultar la información pública de las cooperativas activas y sus frecuencias activas, y saltar desde una frecuencia a la búsqueda de turnos, sin exponer datos administrativos.

## Requirements

### Requirement: Consulta pública de cooperativas activas
El sistema SHALL exponer una consulta de solo lectura, sin autenticación, que retorne únicamente cooperativas activas con sus datos públicos (identificador, nombre, dirección, teléfono y logo), sin RUC ni administradores, y sin filtrar por la cooperativa del usuario autenticado.

#### Scenario: Usuario anónimo consulta cooperativas
- **WHEN** se solicita el listado de cooperativas sin credenciales
- **THEN** el sistema responde con las cooperativas activas y solo sus campos públicos, excluyendo las inactivas

#### Scenario: Usuario con roles combinados consulta cooperativas
- **WHEN** un usuario con roles `ADMIN_COOPERATIVA` y `PASAJERO` solicita el listado
- **THEN** el sistema retorna todas las cooperativas activas, no solo la propia

### Requirement: Consulta pública de frecuencias activas de una cooperativa
El sistema SHALL exponer sin autenticación las frecuencias en estado activo de una cooperativa activa sobre rutas activas, con ruta origen–destino, modalidad de horario, días de operación y categoría `NORMAL` o `VIP`.

#### Scenario: Cooperativa con frecuencias activas
- **WHEN** se consultan las frecuencias de una cooperativa activa con frecuencias activas
- **THEN** el sistema retorna únicamente las frecuencias activas con sus datos públicos

#### Scenario: Cooperativa sin frecuencias o inactiva
- **WHEN** se consultan las frecuencias de una cooperativa sin frecuencias activas, o de una cooperativa inactiva o inexistente
- **THEN** el sistema retorna una lista vacía en el primer caso y un error de recurso no encontrado en los demás

### Requirement: Pestaña Cooperativas con tarjetas y modal de frecuencias
La interfaz SHALL mostrar en la pestaña «Cooperativas» de «Reservas» una tarjeta por cooperativa activa donde el logo es el elemento más destacado, junto con nombre, dirección y teléfono, y SHALL abrir al seleccionarla un modal con sus frecuencias activas, o un mensaje informativo si no tiene.

#### Scenario: Tarjetas con y sin logo
- **WHEN** el usuario abre la pestaña «Cooperativas»
- **THEN** cada cooperativa activa se muestra en una tarjeta con logo destacado, o con un icono de respaldo si no tiene logo

#### Scenario: Sin cooperativas activas
- **WHEN** no existen cooperativas activas
- **THEN** la pestaña muestra un mensaje informativo de estado vacío

#### Scenario: Modal de frecuencias
- **WHEN** el usuario selecciona una cooperativa
- **THEN** se abre un modal con sus frecuencias activas y un botón «Reservar» por frecuencia, o un mensaje claro si no tiene frecuencias activas

### Requirement: Salto a la búsqueda desde una frecuencia
Al pulsar «Reservar» en una frecuencia, el sistema SHALL cerrar el modal, cambiar a la pestaña «Reservar» en el paso «Salidas», precargar origen y destino de la ruta, establecer la fecha de hoy si la frecuencia opera ese día o el próximo día de operación, activar el filtro de esa cooperativa y ejecutar la búsqueda automáticamente.

#### Scenario: Frecuencia que opera hoy
- **WHEN** el usuario pulsa «Reservar» en una frecuencia cuyos días de operación incluyen la fecha actual
- **THEN** se precargan origen, destino, fecha actual y filtro de cooperativa, y se muestran los resultados de la búsqueda

#### Scenario: Frecuencia que no opera hoy
- **WHEN** el usuario pulsa «Reservar» en una frecuencia que no opera en la fecha actual
- **THEN** la fecha precargada es el próximo día de operación de la frecuencia
