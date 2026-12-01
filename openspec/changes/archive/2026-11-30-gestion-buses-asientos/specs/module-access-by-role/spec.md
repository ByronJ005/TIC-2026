# Spec Delta

## MODIFIED Requirements

### Requirement: Manejo de módulos no construidos
Para aquellos módulos del menú que aún no han sido implementados, al hacer clic en el enlace, el sistema DEBE presentar una vista en blanco con el nombre del módulo respectivo. El módulo "Buses" del Administrador de Cooperativa DEBE presentar su gestión real de buses y asientos y no la vista de módulo en construcción.

#### Scenario: Navegación hacia un módulo placeholder
- **GIVEN** que un usuario hace clic en un módulo que aún no cuenta con interfaz de negocio construida (ej. "Turnos", "Reservas", etc.)
- **WHEN** la aplicación procesa la navegación
- **THEN** el sistema renderiza una vista con el título del módulo correspondiente y un mensaje de módulo en construcción

#### Scenario: Navegación hacia Buses
- **GIVEN** que un usuario con rol `ADMIN_COOPERATIVA` hace clic en el módulo "Buses"
- **WHEN** la aplicación procesa la navegación
- **THEN** el sistema renderiza la gestión de buses y no el mensaje de módulo en construcción
