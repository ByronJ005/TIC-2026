# Spec Delta

## MODIFIED Requirements

### Requirement: Registro de rutas específicas
El administrador SHALL poder registrar rutas específicas con los mismos campos, formatos y validaciones de las rutas generales (nombre con prefijo, distancia, tiempo, paradas secuenciales, origen distinto del destino, descripción, texto adicional con sus límites y opción marcada por defecto "Crear también la ruta de retorno"). Las rutas MUST NOT incluir precio y MUST usar el catálogo de localidades.

#### Scenario: CP-92 Registrar una ruta específica con datos válidos
- **GIVEN** que el Administrador está en "Mis rutas" y pulsa "Nueva ruta"
- **WHEN** selecciona Origen y Destino distintos, ingresa distancia mayor a 0 y tiempo estimado válido, define sus localidades, mantiene marcada "Crear también la ruta de retorno" y confirma sin que exista previamente el retorno en su cooperativa
- **THEN** el sistema registra en la misma petición la ruta específica y su ruta de retorno (Origen y Destino invertidos, misma distancia, tiempo, sufijo, descripción y paradas en orden inverso si existen), ambas "Activa" e independientes entre sí en "Mis rutas"

## ADDED Requirements

### Requirement: Creación automática opcional de ruta de retorno en cooperativa
Al registrar una ruta específica, el sistema SHALL respetar la opción "Crear también la ruta de retorno" (marcada por defecto) dentro del alcance exclusivo de la cooperativa del usuario. Si se desmarca, MUST crear únicamente la ruta ingresada; si el retorno ya existe en esa misma cooperativa con igual distancia, MUST omitirlo sin duplicar y mostrar "Ruta registrada. La ruta de retorno ya existía".

#### Scenario: CA-84.1 Registrar ruta específica sin ruta de retorno
- **GIVEN** que el Administrador de cooperativa está en el formulario de nueva ruta específica
- **WHEN** completa datos válidos, desmarca "Crear también la ruta de retorno" y confirma
- **THEN** el sistema registra únicamente la ruta ingresada en "Mis rutas" sin crear ruta de retorno

#### Scenario: CA-84.2 Omitir retorno específico ya existente en la cooperativa
- **GIVEN** que la cooperativa ya tiene registrada la ruta en sentido inverso con la misma distancia
- **WHEN** el Administrador de cooperativa registra la ruta principal con "Crear también la ruta de retorno" marcada
- **THEN** el sistema registra únicamente la ruta principal en "Mis rutas" sin duplicar el retorno y muestra "Ruta registrada. La ruta de retorno ya existía"
