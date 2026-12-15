# Spec Delta

## MODIFIED Requirements

### Requirement: Manejo de módulos no construidos
Para aquellos módulos del menú que aún no han sido implementados, al hacer clic en el enlace, el sistema DEBE (SHALL) presentar una vista en blanco con el nombre del módulo respectivo. Los módulos "Buses" y "Turnos" del Administrador de Cooperativa DEBEN presentar su gestión real y no la vista de módulo en construcción. El módulo "Reservas" DEBE presentar su interfaz real de consulta (pestañas «Reservar», «Historial» y «Cooperativas») y no la vista de módulo en construcción.

#### Scenario: Navegación hacia un módulo placeholder
- **GIVEN** que un usuario hace clic en un módulo que aún no cuenta con interfaz de negocio construida
- **WHEN** la aplicación procesa la navegación
- **THEN** el sistema renderiza una vista con el título del módulo correspondiente y un mensaje de módulo en construcción

#### Scenario: Navegación hacia Buses
- **GIVEN** que un usuario con rol `ADMIN_COOPERATIVA` hace clic en el módulo "Buses"
- **WHEN** la aplicación procesa la navegación
- **THEN** el sistema renderiza la gestión de buses y no el mensaje de módulo en construcción

#### Scenario: Navegación hacia Turnos
- **GIVEN** que un usuario con rol `ADMIN_COOPERATIVA` hace clic en el módulo "Turnos"
- **WHEN** la aplicación procesa la navegación
- **THEN** el sistema renderiza la gestión de frecuencias y turnos y la vista «Turnos afectados», y no el mensaje de módulo en construcción

#### Scenario: Navegación hacia Reservas
- **GIVEN** que un usuario con rol `PASAJERO` o `SECRETARIA_COOPERATIVA` hace clic en el módulo "Reservas"
- **WHEN** la aplicación procesa la navegación
- **THEN** el sistema renderiza las pestañas «Reservar», «Historial» y «Cooperativas» con la búsqueda y visualización de turnos, y no el mensaje de módulo en construcción
