# Spec Delta

## MODIFIED Requirements

### Requirement: Capacidad por tipo de bus y distribución por piso
El sistema SHALL exigir una cantidad de asientos entre 40 y 45 para `ESTANDAR` y entre 43 y 64 para `DOBLE_PISO`. Para `DOBLE_PISO` MUST indicarse la cantidad del primer piso entre 12 y 16 asientos; la diferencia (`capacidad - primer_piso`) corresponde automáticamente al segundo piso.

#### Scenario: Capacidad fuera del rango del tipo
- **WHEN** el administrador ingresa una capacidad fuera de 40–45 para `ESTANDAR` o fuera de 43–64 para `DOBLE_PISO`
- **THEN** el sistema impide guardar e indica el rango permitido para el tipo de bus

#### Scenario: Distribución de dos pisos inválida
- **WHEN** el administrador registra o edita un bus de dos pisos con una cantidad del primer piso menor a 12 o mayor a 16
- **THEN** el sistema impide guardar e indica que el primer piso debe tener entre 12 y 16 asientos

#### Scenario: Distribución válida de dos pisos
- **WHEN** el administrador registra o edita un bus `DOBLE_PISO` con capacidad entre 43 y 64 y primer piso entre 12 y 16
- **THEN** el sistema asigna los asientos `1..primer_piso` al piso 1 y los restantes (`capacidad - primer_piso`) al piso 2
