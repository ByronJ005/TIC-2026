# Terminal Fare Parameters Specification

## Purpose

Expone, solo para consulta, las tarifas preferenciales nacionales y la tasa de ingreso al andén del Terminal de Loja como parámetros normativos que ningún rol puede alterar desde la aplicación.

## Requirements

### Requirement: Tarifas preferenciales nacionales de solo lectura
El sistema DEBE mantener precargado y mostrar un descuento del 50% para Tercera Edad, Persona con Discapacidad, Estudiantes y Menores de Edad como filas independientes, con su base normativa, en modo estrictamente de solo lectura para todos los roles.

#### Scenario: CA-118 Consulta de tarifas nacionales
- **GIVEN** un `ADMIN_COOPERATIVA` en la pestaña "Tarifas" o el Administrador General en "Precios generales"
- **WHEN** visualiza los parámetros globales
- **THEN** ve las cuatro tarifas con su porcentaje y base normativa, sin botones de edición, desactivación ni eliminación

### Requirement: Tasa de ingreso al andén del terminal de solo lectura
El sistema DEBE mostrar la tasa de ingreso al andén del Terminal Terrestre de Loja (`$0.10` para pasajeros generales y `$0.05` para exonerados del 50%) como valor informativo no editable que no se suma al precio de las reservas.

#### Scenario: Consulta de la tasa del terminal
- **GIVEN** un usuario autorizado en la sección de parámetros globales
- **WHEN** visualiza la tasa del terminal
- **THEN** ve `$0.10` y `$0.05` con su base normativa y una indicación de que se cobra directamente al pasajero, sin controles de edición

### Requirement: Sin operaciones de escritura sobre los parámetros
La API NO DEBE exponer operaciones para editar, eliminar ni desactivar tarifas nacionales ni la tasa del terminal; sus valores solo cambian mediante modificación técnica controlada.

#### Scenario: Intento de modificación por la API
- **GIVEN** cualquier usuario autenticado, incluido `ADMIN_GENERAL`
- **WHEN** intenta enviar una modificación o eliminación de estos parámetros
- **THEN** el sistema rechaza la solicitud porque la operación no existe y los valores permanecen intactos
