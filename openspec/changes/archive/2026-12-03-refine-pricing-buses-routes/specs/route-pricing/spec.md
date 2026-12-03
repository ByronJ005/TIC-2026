# Spec Delta

## MODIFIED Requirements

### Requirement: Ajuste porcentual masivo con vista previa de solo lectura
El ajuste masivo SHALL aceptar únicamente un porcentaje positivo entre `1%` y `200%` (hasta 2 decimales). Ejecutado por `ADMIN_GENERAL` MUST aplicar a todas las rutas activas con precio del terminal (generales y específicas de cooperativas activas, omitiendo cooperativas desactivadas) mostrando el alcance (`General` o cooperativa) en la vista previa; ejecutado por `ADMIN_COOPERATIVA` MUST aplicar solo a sus rutas específicas activas con precio.

#### Scenario: CA-107 Previsualizar y aplicar con redondeo hacia arriba
- **GIVEN** rutas con precio `$1.25` y `$1.70` y una ruta sin precio
- **WHEN** el administrador ingresa `12%`, genera la vista previa y confirma
- **THEN** la vista previa muestra `$1.25` → `$1.40` y `$1.70` → `$1.904` → `$1.95`, avisa que la ruta sin precio se omite y, al confirmar, actualiza las rutas válidas en una sola transacción con su historial y el evento global

#### Scenario: CA-112 Ajuste masivo del Administrador General a generales y específicas omitiendo cooperativas desactivadas
- **GIVEN** rutas generales activas con precio, rutas específicas activas con precio de una cooperativa activa y una ruta específica activa con precio de una cooperativa desactivada
- **WHEN** el Administrador General previsualiza un ajuste de `+10%` y confirma
- **THEN** la vista previa muestra cada fila elegible con badge `General` o nombre de cooperativa, omite la ruta de la cooperativa desactivada y actualiza en una sola transacción las rutas generales y las específicas de cooperativas activas

#### Scenario: CA-109 Porcentaje fuera de rango
- **GIVEN** el modal de ajuste porcentual
- **WHEN** el usuario ingresa un valor menor a `1%` (incluyendo `0%` o negativos) o mayor a `200%`
- **THEN** el sistema impide generar la vista previa y muestra "El porcentaje debe estar entre 1% y +200%"

#### Scenario: CA-110 Sin rutas con precio vigente
- **GIVEN** que ninguna ruta elegible del alcance tiene precio vigente activo
- **WHEN** el administrador intenta aplicar un ajuste porcentual
- **THEN** el sistema impide la operación y muestra "No existen rutas con precio vigente para aplicar un ajuste porcentual"

### Requirement: Bloqueo de ajustes fuera de rango
Si el precio redondeado de alguna fila supera el máximo permitido (`$99.95`), la vista previa SHALL resaltar esas filas en error y el sistema MUST bloquear la confirmación en interfaz y backend.

#### Scenario: CA-108 Fila fuera de rango
- **GIVEN** una ruta con precio `$60.00`
- **WHEN** el administrador previsualiza `+100%` (resulta `$120.00`)
- **THEN** la fila se marca en error indicando el rango permitido (`$0.35` – `$99.95`) y el botón de confirmar queda deshabilitado

#### Scenario: Confirmación forzada por la API
- **GIVEN** un ajuste cuyo resultado deja alguna ruta por encima de `$99.95`
- **WHEN** se envía la confirmación directamente a la API
- **THEN** el backend rechaza la operación completa sin cambios parciales

### Requirement: Atomicidad e historial de precios por ruta
Cada precio fijo, ajuste masivo o reversión de ajuste masivo SHALL ejecutarse en una única transacción que actualice el precio vigente, el historial inmutable por ruta (con tipo `FIJO`, `PORCENTAJE` o `REVERSION`) y, cuando corresponda, el registro global de operación, sin dejar registros parciales ante fallo.

#### Scenario: Fallo parcial revierte todo
- **GIVEN** un ajuste masivo o reversión en el que una ruta falla durante la persistencia
- **WHEN** la transacción se revierte
- **THEN** ninguna ruta cambia de precio y no existe historial ni estado parcial del intento

#### Scenario: CA-111 Consultar el historial de una ruta
- **GIVEN** una ruta con varios cambios de precio fijos, porcentuales y reversiones
- **WHEN** el usuario autorizado pulsa "Ver historial"
- **THEN** el sistema abre un modal de solo lectura ordenado del más reciente al más antiguo con fecha y hora, precio anterior, precio nuevo, tipo (`Fijo`, `Porcentaje` o `Reversión`), porcentaje, motivo y usuario responsable

### Requirement: Auditoría de precios de rutas
Toda asignación, edición, ajuste masivo y reversión de ajuste masivo SHALL registrarse en auditoría (módulo `PRECIOS_TARIFAS`), incluidos intentos rechazados o fallidos, con usuario, rol, cooperativa cuando aplique, fecha y hora, acción, entidad, resultado, motivo y valores anterior y nuevo, sin datos sensibles.

#### Scenario: Registro de intentos exitosos y rechazados
- **GIVEN** un administrador que asigna un precio válido, revierte un ajuste masivo o realiza un intento inválido
- **WHEN** las operaciones finalizan
- **THEN** existe un registro de auditoría exitoso con valores anterior y nuevo y otro rechazado con el motivo

### Requirement: Notificaciones a pasajeros con reservas futuras por cambios de precio
Ante un cambio de precio fijo, un ajuste porcentual masivo o una reversión con cambios efectivos, el sistema SHALL invocar el enlace documentado de reservas futuras para notificar (in-app y correo) únicamente a pasajeros con reservas activas futuras (`RESERVADO` o `CONFIRMADO`) en las rutas afectadas, excluyendo usuarios sin reservas, reservas canceladas o expiradas, viajes realizados y administradores de cooperativa.

#### Scenario: CA-113 Notificación por cambio de precio fijo (PENDIENTE)
- **GIVEN** una ruta con pasajeros con reservas futuras vigentes y otros sin reservas o con viajes ya realizados
- **WHEN** el administrador actualiza el precio fijo de esa ruta
- **THEN** el sistema notifica únicamente a los pasajeros con reservas futuras por efectuarse en esa ruta

#### Scenario: CA-114 Notificación por ajuste porcentual masivo (PENDIENTE)
- **GIVEN** rutas que cambian efectivamente de precio tras un ajuste porcentual masivo y pasajeros con reservas futuras vigentes en esas rutas
- **WHEN** el administrador confirma el ajuste masivo
- **THEN** el sistema notifica únicamente a los pasajeros con al menos una reserva futura vigente en las rutas modificadas y no notifica a administradores de cooperativa

#### Scenario: Ejecución sin módulo de reservas implementado
- **GIVEN** que aún no existe el módulo de reservas en el sistema
- **WHEN** se cambia un precio fijo, se aplica un ajuste porcentual masivo o se confirma una reversión
- **THEN** el guard documentado devuelve una lista vacía y la operación finaliza sin bloquearse ni crear notificaciones espurias

## ADDED Requirements

### Requirement: Reversión parcial del último ajuste porcentual masivo con vista previa
El sistema SHALL permitir revertir únicamente el último ajuste porcentual masivo no revertido de cada alcance (`GENERAL` para `ADMIN_GENERAL` y `COOPERATIVA` para `ADMIN_COOPERATIVA`). Antes de confirmar, MUST mostrar una vista previa indicando las rutas a restaurar a su precio previo y marcando como omitidas con aviso las rutas modificadas posteriormente o inactivas, impidiendo sobrescribir cambios manuales y bloqueando una segunda reversión de la misma operación.

#### Scenario: CA-114.1 Revertir el último ajuste masivo omitiendo rutas modificadas posteriormente
- **GIVEN** que existe un último ajuste porcentual masivo no revertido donde al menos una ruta fue modificada manualmente después del ajuste y otra conserva el precio dejado por el ajuste
- **WHEN** el administrador abre la reversión del último ajuste masivo, revisa la vista previa y confirma
- **THEN** la vista previa marca con aviso como omitida la ruta modificada posteriormente y muestra la restauración de la ruta elegible; al confirmar, restaura solo la ruta elegible en una transacción, inserta un historial tipo `REVERSION` sin borrar el historial previo, marca la operación como revertida y registra la auditoría

#### Scenario: Impedir revertir dos veces el mismo ajuste masivo
- **GIVEN** que el último ajuste porcentual masivo de un alcance ya fue revertido
- **WHEN** el administrador consulta o intenta revertir nuevamente esa operación
- **THEN** el sistema indica que no existe un ajuste masivo pendiente de reversión y rechaza cualquier intento repetido desde la API

#### Scenario: Bloquear confirmación cuando todas las rutas fueron modificadas posteriormente
- **GIVEN** un último ajuste masivo no revertido en el que todas las rutas afectadas tuvieron cambios posteriores de precio
- **WHEN** el administrador genera la vista previa de reversión
- **THEN** el sistema marca todas las rutas como omitidas con su motivo y deshabilita la confirmación sin persistir cambios
