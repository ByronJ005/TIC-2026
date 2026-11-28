# Spec Delta

## MODIFIED Requirements

### Requirement: Acceso a módulos del Administrador de Cooperativa
El sistema DEBE mostrar en el menú de navegación del Administrador de Cooperativa únicamente los accesos a los módulos: "Rutas de cooperativa", "Buses", "Turnos" y "Precios y tarifas específicas".

#### Scenario: CP-24 Acceso a módulos de Admin de Cooperativa
- **GIVEN** que un usuario con el rol de "Administrador de Cooperativa" (`ADMIN_COOPERATIVA`) ha iniciado sesión exitosamente
- **WHEN** visualiza el dashboard principal o el menú de navegación lateral
- **THEN** el sistema le muestra únicamente el acceso a los módulos: Rutas de cooperativa, Buses, Turnos y Precios y tarifas específicas

### Requirement: Acceso a módulos por roles combinados
El sistema DEBE computar la unión matemática de los módulos permitidos cuando un usuario posee múltiples roles activos simultáneos.

#### Scenario: CP-27 Acceso a módulos por roles combinados (Admin Coop y Pasajero)
- **GIVEN** que un usuario que posee múltiples roles activos ("Administrador de Cooperativa" y "Pasajero") ha iniciado sesión exitosamente
- **WHEN** visualiza el dashboard principal o el menú de navegación lateral
- **THEN** el sistema le muestra el conjunto exacto de módulos permitidos por ambos roles: Rutas de cooperativa, Buses, Turnos, Precios y tarifas específicas, Reservas y Perfil
