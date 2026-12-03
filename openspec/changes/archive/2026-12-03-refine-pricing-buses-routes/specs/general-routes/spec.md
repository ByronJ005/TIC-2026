# Spec Delta

## MODIFIED Requirements

### Requirement: Registro de ruta general
El sistema SHALL registrar una ruta general con Origen, Destino, Nombre, Distancia, Tiempo estimado, localidades por las que pasa y Estado (Activa por defecto), y una Descripción opcional de hasta 100 caracteres. El precio MUST NOT formar parte de la ruta. Cuando la opción "Crear también la ruta de retorno" permanece marcada (por defecto), MUST crear en la misma petición la ruta de retorno independiente intercambiando Origen y Destino.

#### Scenario: CP-65 Registrar ruta general con datos válidos
- **GIVEN** que el Administrador está en el submódulo "Rutas" y pulsa "Nueva ruta general"
- **WHEN** selecciona un Origen y un Destino distintos, deja vacío el texto adicional del nombre, ingresa una distancia mayor a 0 y un tiempo estimado mayor a 0, mantiene marcada "Solo las de origen y destino" y la opción por defecto "Crear también la ruta de retorno", agrega una descripción y confirma sin que exista previamente el retorno
- **THEN** el sistema registra en la misma petición la ruta principal y la ruta de retorno (Origen y Destino invertidos, misma distancia, tiempo, sufijo y descripción), ambas en estado "Activa" e independientes entre sí, muestra confirmación y las añade al listado

#### Scenario: CP-67 Validar campos obligatorios vacíos
- **GIVEN** que el Administrador está en el formulario de registro de una ruta general
- **WHEN** deja vacíos uno o más campos obligatorios (Origen, Destino, Distancia o Tiempo estimado) y hace clic en "Guardar"
- **THEN** el sistema impide el registro y marca cada campo requerido con su mensaje de error (por ejemplo, "El origen es obligatorio" o "La distancia es obligatoria")

### Requirement: Paradas intermedias secuenciales
La opción "Solo las de origen y destino" SHALL estar marcada por defecto. Al desmarcarla se MUST poder agregar paradas, cada una con Localidad y Número de Orden consecutivo definido manualmente, y se MUST exigir al menos una. Si se crea automáticamente la ruta de retorno, esta MUST almacenar las mismas paradas intermedias en orden inverso.

#### Scenario: CP-71 Registrar paradas intermedias en orden secuencial
- **GIVEN** que el Administrador registra una ruta y desmarca "Solo las de origen y destino"
- **WHEN** agrega varias localidades intermedias definiendo su orden y confirma
- **THEN** el sistema guarda las paradas con su número de orden consecutivo en la ruta principal y, si se generó la ruta de retorno, guarda las mismas paradas en orden secuencial inverso en dicha ruta de retorno

#### Scenario: CP-72 Exigir al menos una parada
- **GIVEN** que el Administrador desmarca "Solo las de origen y destino" sin agregar paradas
- **WHEN** hace clic en "Guardar"
- **THEN** el sistema impide el registro y muestra "Debe agregar al menos una parada intermedia o marcar la opción 'Solo las de origen y destino'"

## ADDED Requirements

### Requirement: Creación automática opcional de ruta de retorno general
Al registrar una ruta general, el sistema SHALL ofrecer la opción "Crear también la ruta de retorno" marcada por defecto. Si se desmarca, MUST registrar únicamente la ruta ingresada; si está marcada y ya existe una ruta general con el mismo Origen, Destino y Distancia del retorno, MUST registrar únicamente la ruta principal sin duplicar el retorno y mostrar un aviso informativo. Ambas rutas MUST quedar independientes tras su creación.

#### Scenario: CA-84.1 Registrar ruta general sin generar ruta de retorno
- **GIVEN** que el Administrador está en el formulario de nueva ruta general
- **WHEN** completa datos válidos, desmarca "Crear también la ruta de retorno" y confirma
- **THEN** el sistema registra únicamente la ruta ingresada en estado "Activa", sin crear ruta de retorno, y muestra "Ruta registrada exitosamente"

#### Scenario: CA-84.2 Omitir creación de ruta de retorno cuando ya existe
- **GIVEN** que ya existe una ruta general con el sentido inverso y la misma distancia
- **WHEN** el Administrador registra la ruta principal con "Crear también la ruta de retorno" marcada
- **THEN** el sistema registra únicamente la ruta principal sin duplicar el retorno y muestra "Ruta registrada. La ruta de retorno ya existía"
