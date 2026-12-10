# Especificación de Requisitos - Módulo de Cooperativas

**Módulo:** Cooperativas  
**Submódulo:** 07 - Gestión de Buses y Asientos  

---

## RF-17: Gestión de Buses

**Prioridad:** Alta  
**Descripción:** El sistema debe permitir al Administrador de Cooperativa gestionar la flota de buses de su organización desde el ítem de menú **"Buses"** (`/dashboard/buses`), incluyendo el registro individual y por lote en tabla rápida, la consulta con búsqueda y filtros, la edición de datos y estructura (tipo, capacidad y distribución por piso) y la gestión de estados (`EN_SERVICIO`, `EN_REPOSO` e `INACTIVO`), garantizando el aislamiento por cooperativa y la generación automática de asientos al crear cada bus.

### Reglas de Negocio Específicas
* **RN-17.1 (Restricción de Acceso, Pertenencia y Cooperativa Activa):**
  * Solo los usuarios con rol `ADMIN_COOPERATIVA` pertenecientes a una cooperativa activa pueden gestionar buses desde el ítem de menú **"Buses"** (`/dashboard/buses`).
  * Se autoriza a quien tenga el rol `ADMIN_COOPERATIVA`, aunque posea otros roles. Un usuario sin dicho rol, incluido quien solo tenga `ADMIN_GENERAL`, recibe HTTP 403.
  * La pertenencia a la cooperativa se valida siempre en el backend con `current_user.cooperativa_id`, nunca confiando en IDs enviados por el frontend. Intentar consultar, editar o cambiar el estado de un bus perteneciente a otra cooperativa devuelve HTTP 403.
  * Si la cooperativa está desactivada, la interfaz oculta la gestión y muestra «Cooperativa desactivada». El backend permite consultas directas de buses y asientos propios en modo solo lectura y rechaza cualquier escritura con HTTP 403.
* **RN-17.2 (Campos Obligatorios, Opcionales y Validaciones del Bus):**
  * **Número de bus (obligatorio):** Entero estrictamente numérico entre **`1` y `999`**. Debe ser **único dentro de la misma cooperativa** (incluyendo buses en estado `INACTIVO`). Otras cooperativas pueden registrar el mismo número de bus sin conflicto.
  * **Placa (obligatoria):** Debe cumplir el formato de placa vehicular ecuatoriana de **3 letras seguidas de guión y 3 o 4 dígitos** (`^[A-Z]{3}-\d{3,4}$`). El sistema recorta espacios sobrantes y normaliza automáticamente las letras a mayúsculas. Debe ser **única a nivel global** en todo el sistema, independientemente de la cooperativa o del estado del bus.
  * **Tipo de bus (obligatorio):** Valor de enumeración **`ESTANDAR`** (un piso) o **`DOBLE_PISO`** (dos pisos).
  * **Cantidad de asientos (obligatoria al crear):** Entero que determina la capacidad total del bus y genera automáticamente los asientos numerados secuencialmente desde `1` hasta `N` en estado `Activo` (ver RF-18). Su rango válido depende del tipo de bus:
    * Para `ESTANDAR`: entre **`40` y `45`** asientos.
    * Para `DOBLE_PISO`: entre **`43` y `64`** asientos. Se indica la cantidad del primer piso, entre **`12` y `16`** asientos; la diferencia corresponde al segundo piso.
  * **Marca (opcional):** Texto de hasta `50` caracteres (se recortan espacios sobrantes; si queda vacío se almacena como nulo).
  * **Año de fabricación (opcional):** Entero mayor o igual a **`2000`** y menor o igual al **año actual**.
* **RN-17.3 (Registro Individual y Registro por Lote en Tabla Rápida):**
  * **Registro individual:** Registra un único bus con los campos de RN-17.2 y genera sus asientos `1..N` en estado `Activo` dentro de una única transacción.
  * **Registro por lote (tabla rápida):** Permite registrar entre **`1` y `30` buses** (máximo `30` por operación) en un solo envío:
    * El administrador define los parámetros base del lote: cantidad de buses (`1` a `30`), número de bus inicial (entero en el rango `1` a `999`), tipo de bus, cantidad de asientos, cantidad del primer piso (obligatoria cuando el tipo base es `DOBLE_PISO`, entre `12` y `16`, asignando la diferencia al segundo piso) y, opcionalmente, marca y año de fabricación.
    * El sistema construye una tabla rápida editable con una fila por cada bus, autocompletando el número de bus en secuencia ascendente y replicando tipo de bus, cantidad de asientos, cantidad del primer piso (cuando aplica), marca y año. Todas las columnas (`número de bus`, `tipo de bus`, `cantidad de asientos`, `primer piso`, `marca`, `año` y `placa`) permanecen editables fila por fila antes de confirmar.
    * El administrador ingresa la placa única de cada fila y puede ajustar cualquier dato individual antes de guardar, incluida la cantidad del primer piso para filas de tipo `DOBLE_PISO`. El último número autogenerado de la secuencia (`numero_inicial + cantidad - 1`) no puede superar `999`.
    * El sistema valida cada fila según RN-17.2, además de verificar que no existan números de bus duplicados ni placas duplicadas dentro del mismo lote ni conflictos con buses previamente registrados.
    * La persistencia de todos los buses del lote y de todos sus asientos se ejecuta en una **única transacción atómica**: si una o más filas fallan validación o unicidad, no se guarda ningún bus ni asiento parcial y se indican claramente las filas con error.
* **RN-17.4 (Estados del Bus y Ciclo de Vida):**
  * Cada bus utiliza un único campo de estado con exactamente tres valores:
    1. **`EN_SERVICIO`:** Bus activo de flota titular, elegible para la programación regular de turnos.
    2. **`EN_REPOSO`:** Bus activo en retén o respaldo, disponible para cubrir contingencias o turnos aplazados.
    3. **`INACTIVO`:** Baja lógica del bus (fuera de circulación), sin eliminación física ni pérdida de historial.
  * Todo bus (creado individualmente o por lote) **nace siempre en estado `EN_SERVICIO`**.
  * El administrador puede alternar un bus activo entre `EN_SERVICIO` y `EN_REPOSO`, o cambiarlo a `INACTIVO` previa confirmación.
  * Cambiar un bus de `EN_SERVICIO` a `EN_REPOSO` únicamente lo excluye de **nuevas** programaciones regulares de turnos, sin afectar ni bloquear los turnos que ya tenga asignados.
  * Al **reactivar** un bus que se encuentra en estado `INACTIVO`, el sistema muestra un modal de confirmación donde el administrador **selecciona obligatoriamente el nuevo estado operativo** (`EN_SERVICIO` o `EN_REPOSO`).
* **RN-17.5 (Edición de Buses y Bloqueo Estructural por Turnos o Reservas):**
  * Se permite editar los datos de un bus en cualquiera de sus estados, **incluidos los buses en estado `INACTIVO`**; editar un bus inactivo no altera su estado ni lo reactiva.
  * Todos los campos modificados deben cumplir nuevamente las validaciones y reglas de unicidad de RN-17.2.
  * El formulario de edición de estructura del bus (`tipo_bus`, `cantidad_asientos` y distribución del `primer_piso`) vive **únicamente en «Editar bus»**.
  * Mientras el bus **no tenga turnos ni reservas asociadas** (verificado mediante `TripReservationGuard`), el administrador puede modificar `tipo_bus`, `cantidad_asientos` y distribución por piso manteniendo la coherencia entre rangos; al guardar, el sistema actualiza los asientos del bus según RF-18 conservando el estado `Activo`/`Inactivo` de los asientos que permanecen y garantizando al menos `10` asientos activos.
  * Si el bus **ha tenido cualquier turno o reserva asociada**, incluso finalizada o cancelada, `tipo_bus`, `cantidad_asientos` y la distribución por piso quedan bloqueados en la interfaz y el backend. Solo se pueden editar los datos descriptivos (`numero_bus`, `placa`, `marca`, `anio_fabricacion`).
* **RN-17.6 (Desactivación de Bus y Enlace Documentado con Turnos y Reservas):**
  * La desactivación (`INACTIVO`) es un borrado lógico previa confirmación; los buses no pueden eliminarse físicamente.
  * Antes de cambiar la estructura, el backend consulta el guard documentado (`TripReservationGuard`) para detectar cualquier asociación histórica; antes de desactivar, consulta los turnos en curso y futuros afectados.
  * **Guard operativo de Turnos:** `DatabaseTripReservationGuard` consulta historial, turnos en curso y turnos futuros con su estado efectivo. Las consultas de reservas devuelven vacío hasta que exista el módulo de Reservas.
  * **Baja normal:** si hay turnos futuros, se informa el número de turnos y reservas afectados. Al confirmar, los turnos pasan a `PENDIENTE_REPROGRAMACION`, conservan sus reservas vigentes, se cierra la venta y se abre «Turnos afectados».
  * **Baja de emergencia:** si hay un turno en curso, se bloquea la baja normal. La baja de emergencia exige un motivo de 10 a 200 caracteres y escribir `CONFIRMAR`. Interrumpe el turno en curso, envía los turnos futuros a «Turnos afectados», ofrece crear un refuerzo de rescate y registra `BAJA_EMERGENCIA` en la auditoría de Turnos.
* **RN-17.7 (Listado, Búsqueda y Filtros):**
  * El listado muestra los buses pertenecientes a la cooperativa del administrador autenticado con número de bus, placa, tipo de bus, resumen de capacidad (asientos activos sobre total), marca, año de fabricación y estado.
  * Permite buscar por número de bus o placa y filtrar por estado (`EN_SERVICIO`, `EN_REPOSO`, `INACTIVO`) y tipo de bus (`ESTANDAR`, `DOBLE_PISO`). Cuando no existen coincidencias muestra un mensaje informativo.
* **RN-17.8 (Auditoría):**
  * Toda creación individual, creación por lote, edición y cambio de estado se registra en auditoría, incluidos intentos rechazados o fallidos. Se incluye usuario, rol, cooperativa, fecha/hora, acción, módulo `BUSES`, entidad, resultado, motivo y valores anterior y nuevo cuando corresponda. Los registros exitosos del lote comparten identificador; si se revierte, no quedan registros de éxito y se registra un evento de fallo o rechazo del lote.

### Criterios de Aceptación (Escenarios BDD)

**CA-127: Registrar un bus individual con datos válidos y generar sus asientos automáticamente**
* **Dado** que el Administrador de Cooperativa se encuentra en el submódulo "Buses" de su cooperativa activa y abre el formulario de registro individual.
* **Cuando** ingresa los datos del bus (número entero `1–999` único en la cooperativa; placa `^[A-Z]{3}-\d{3,4}$` única globalmente; tipo `ESTANDAR` con capacidad permitida entre `40–45` o `DOBLE_PISO` con capacidad permitida entre `43–64`; para dos pisos, cantidad del primer piso entre `12` y `16` y la diferencia para el segundo; marca opcional de hasta `50` caracteres y año opcional entre `2000` y el año actual) y confirma.
* **Entonces** el sistema registra el bus en estado `EN_SERVICIO`, genera automáticamente todos sus asientos numerados secuencialmente en estado `Activo`, muestra el mensaje "Bus registrado exitosamente", lo añade al listado y registra la operación en la auditoría.

**CA-128: Validar los datos del bus**
* **Dado** que el Administrador de Cooperativa se encuentra registrando o editando un bus.
* **Cuando** ingresa datos inválidos (número fuera de `1–999` o repetido en su cooperativa; placa fuera de `^[A-Z]{3}-\d{3,4}$` o repetida globalmente; tipo distinto de `ESTANDAR` o `DOBLE_PISO`; capacidad fuera de `40–45` o `43–64` respectivamente; cantidad de asientos del primer piso fuera de `12–16` en un bus de dos pisos; marca de más de `50` caracteres o año fuera de `2000` al año actual).
* **Entonces** el sistema impide guardar e identifica los campos y motivos de error.

**CA-129: Registrar un lote de buses mediante tabla rápida editable**
* **Dado** que el Administrador de Cooperativa se encuentra en el submódulo "Buses" y abre la opción de registro por lote.
* **Cuando** define entre `1` y `30` buses con secuencia inicial cuyo último número no supere `999` y completa cada fila con datos válidos (número `1–999` único en la cooperativa; placa `^[A-Z]{3}-\d{3,4}$` única globalmente; tipo `ESTANDAR` o `DOBLE_PISO`; capacidad `40–45` o `43–64` respectivamente; en dos pisos, primer piso entre `12` y `16` y la diferencia para el segundo; marca opcional de hasta `50` caracteres y año opcional entre `2000` y el año actual), sin duplicados dentro del lote, y confirma.
* **Entonces** el sistema valida todas las filas en conjunto, registra todos los buses del lote en estado `EN_SERVICIO` junto con sus respectivos asientos activos dentro de una única transacción, muestra un mensaje de confirmación y registra la operación en la auditoría.

**CA-130: Impedir el registro por lote ante exceso de cantidad o errores en alguna fila (atomicidad)**
* **Dado** que el Administrador de Cooperativa intenta registrar un lote de buses.
* **Cuando** solicita una cantidad mayor a `30` buses, una secuencia inicial cuyo último número supera `999`, o confirma una tabla rápida donde al menos una fila presenta placa inválida, número de bus o placa duplicada dentro del lote o ya existente en el sistema, capacidad fuera del rango de su tipo de bus o distribución de primer piso inválida.
* **Entonces** el sistema impide persistir el lote, resalta las filas con error indicando el motivo y no registra ningún bus ni asiento parcial.

**CA-131: Editar datos de un bus en estado activo o inactivo**
* **Dado** que el Administrador de Cooperativa visualiza un bus de su cooperativa en estado `EN_SERVICIO`, `EN_REPOSO` o `INACTIVO`.
* **Cuando** abre «Editar bus», modifica campos permitidos (número `1–999` único en la cooperativa; placa `^[A-Z]{3}-\d{3,4}$` única globalmente; marca opcional de hasta `50` caracteres; año opcional entre `2000` y el año actual; tipo `ESTANDAR` con `40–45` asientos o `DOBLE_PISO` con `43–64` y primer piso entre `12` y `16` asignando la diferencia al segundo, si su estructura no está bloqueada y conserva al menos `10` asientos activos) y confirma.
* **Entonces** el sistema actualiza los datos del bus conservando su estado actual (sin reactivarlo si estaba `INACTIVO`), muestra el mensaje "Bus actualizado exitosamente" y registra la acción en la auditoría.

**CA-132: Cambiar estado operativo entre En Servicio y En Reposo**
* **Dado** que el Administrador de Cooperativa visualiza un bus activo de su cooperativa en estado `EN_SERVICIO` o `EN_REPOSO`.
* **Cuando** cambia su estado operativo al estado alterno (`EN_REPOSO` o `EN_SERVICIO`) y confirma la acción.
* **Entonces** el sistema actualiza el estado del bus sin afectar turnos ya asignados, refleja el cambio en el listado y registra la operación en la auditoría.

**CA-133: Desactivar un bus sin turnos ni reservas activas**
* **Dado** que el Administrador de Cooperativa visualiza un bus activo de su cooperativa sin turnos ni reservas asociadas.
* **Cuando** selecciona la acción "Desactivar" y confirma el diálogo de confirmación.
* **Entonces** el sistema cambia el estado del bus a `INACTIVO` mediante baja lógica, conserva su información y asientos, muestra el mensaje "Bus desactivado exitosamente" y registra la operación en la auditoría.

**CA-134: Reactivar un bus inactivo eligiendo su nuevo estado operativo**
* **Dado** que el Administrador de Cooperativa visualiza un bus de su cooperativa en estado `INACTIVO`.
* **Cuando** selecciona la acción "Activar", elige en el modal de confirmación si el bus volverá en estado `EN_SERVICIO` o `EN_REPOSO` y confirma la operación.
* **Entonces** el sistema actualiza el bus exactamente al estado operativo seleccionado, muestra el mensaje de confirmación y registra la reactivación en la auditoría.

**CA-135: Desactivar un bus con turnos activos solicitando confirmación y redirigiendo a turnos afectados**
* **Dado** que un bus activo de la cooperativa tiene turnos futuros activos asignados y ningún turno en curso.
* **Cuando** el Administrador de Cooperativa selecciona "Desactivar" y confirma el modal que advierte el número de turnos y reservas afectados y la necesidad de aplazarlos o cancelarlos.
* **Entonces** el sistema cambia el bus a `INACTIVO`, marca los turnos futuros como `PENDIENTE_REPROGRAMACION`, conserva sus reservas, impide nuevas reservas y redirige a «Turnos afectados».

**CA-136: Bloquear la gestión de buses cuando la cooperativa está desactivada**
* **Dado** que la cooperativa del Administrador de Cooperativa se encuentra en estado "Desactivada".
* **Cuando** intenta acceder al submódulo "Buses".
* **Entonces** el sistema oculta las secciones de gestión y muestra únicamente el mensaje "Cooperativa desactivada" indicando que el Administrador General ha deshabilitado su cooperativa, mientras el backend conserva la información en modo solo lectura y rechaza cualquier escritura con HTTP 403.

---

## RF-18: Gestión de Asientos por Bus

**Prioridad:** Alta  
**Descripción:** El sistema debe permitir al Administrador de Cooperativa visualizar el croquis por piso y administrar el estado (`Activo` / `Inactivo`) de los asientos generados para cada bus de su cooperativa, respetando un mínimo de `10` asientos activos y reflejando automáticamente los cambios de estructura realizados desde «Editar bus» mientras el bus no tenga turnos ni reservas asociadas.

### Reglas de Negocio Específicas
* **RN-18.1 (Restricción de Acceso y Pertenencia):**
  * Aplica exactamente las mismas reglas de rol (`ADMIN_COOPERATIVA`), validación de pertenencia por `current_user.cooperativa_id` y bloqueo por cooperativa desactivada establecidas en RN-17.1. Intentar consultar o modificar asientos de un bus perteneciente a otra cooperativa devuelve HTTP 403.
* **RN-18.2 (Estructura y Generación Automática de Asientos):**
  * Cada asiento pertenece a un único bus y cuenta con número secuencial único del `1` al total, piso y estado `Activo` / `Inactivo`. La numeración empieza en el primer piso y continúa en el segundo.
  * El croquis simplificado muestra dos asientos a cada lado del pasillo por fila y una última fila incompleta si corresponde. Los asientos inactivos conservan su número y posición.
  * Los asientos se generan automáticamente al crear el bus en RF-17 en estado `Activo`.
  * No existe edición de atributos individuales del asiento (no se modifica su número ni se agregan propiedades adicionales por asiento); en «Gestionar asientos» únicamente se consulta el croquis y se cambia el estado de cada asiento entre `Activo` e `Inactivo`.
* **RN-18.3 (Activación y Desactivación de Asientos Individuales y Mínimo de Asientos Activos):**
  * Desde el listado de buses, cada bus ofrece la acción **"Gestionar asientos"**, que abre un modal o vista mostrando el croquis por piso con todos sus asientos ordenados numéricamente, distinguiendo visualmente los asientos `Activos` de los `Inactivos` junto con el contador de asientos activos sobre el total.
  * El administrador puede activar o desactivar un asiento sin reservas activas. El tratamiento de asientos dañados con reservas queda pendiente de integración con Reservas.
  * Todo bus debe mantener siempre un **mínimo de `10` asientos activos**. El sistema impide desactivar un asiento si al hacerlo el bus quedaría con menos de `10` asientos activos (tanto en interfaz como en backend) y muestra un mensaje recomendando desactivar por completo el bus (`INACTIVO`) si se requiere inhabilitar más asientos.
* **RN-18.4 (Sincronización de Asientos ante Ajuste de Estructura desde «Editar bus»):**
  * No se permite agregar asientos sueltos fuera del rango secuencial; la modificación de tipo, capacidad total (`40` a `45` para `ESTANDAR`; `43` a `64` para `DOBLE_PISO`, con primer piso entre `12` y `16` y la diferencia al segundo piso) o distribución por piso se realiza **únicamente desde «Editar bus»** (RN-17.5).
  * El ajuste de estructura está permitido **únicamente si el bus aún no tiene turnos ni reservas asociadas** (verificado en backend mediante `TripReservationGuard`).
  * Al actualizar la estructura del bus:
    * Todos los asientos que permanecen (`1` hasta `min(N, M)`) **conservan su estado `Activo` / `Inactivo` previo** y actualizan únicamente su `piso` conforme a la nueva distribución.
    * Al incrementar la capacidad de `N` a `M` (`M > N`), el sistema crea los nuevos asientos secuenciales (`N+1` hasta `M`) en estado `Activo` con el piso correspondiente.
    * Al reducir la capacidad de `N` a `M` (`M < N`), el sistema elimina los asientos excedentes del final (`M+1` hasta `N`), siempre que el bus conserve al menos `10` asientos activos tras la reducción; de lo contrario, el ajuste es rechazado.
  * Una vez que el bus ha tenido un turno o reserva, incluso cancelado o finalizado, tipo, capacidad y distribución por piso quedan bloqueados en interfaz y backend. La auditoría conserva el número y estado anterior de los asientos eliminados.
* **RN-18.5 (Auditoría):**
  * Toda activación o desactivación individual de asientos y todo ajuste de estructura que agregue, elimine o reasigne piso de asientos se registra en auditoría bajo el módulo `BUSES`, incluyendo usuario, rol, cooperativa, fecha/hora, acción, entidad afectada, resultado (`EXITOSA`, `RECHAZADA` o `ERROR`) y valores anterior y nuevo.

### Criterios de Aceptación (Escenarios BDD)

**CA-137: Visualizar el croquis y listado de asientos generados para un bus**
* **Dado** que existe un bus registrado en la cooperativa con sus asientos generados automáticamente.
* **Cuando** el Administrador de Cooperativa selecciona la acción "Gestionar asientos" sobre ese bus.
* **Entonces** el sistema muestra el croquis por piso con los asientos numerados, su estado (`Activo` o `Inactivo`) y el contador de activos sobre el total, sin controles para editar el número del asiento ni la capacidad del bus.

**CA-138: Desactivar y reactivar un asiento individual de un bus**
* **Dado** que el Administrador de Cooperativa se encuentra en la vista "Gestionar asientos" de un bus de su cooperativa que cuenta con más de `10` asientos activos y el asiento seleccionado no tiene reservas activas.
* **Cuando** cambia el estado de un asiento de `Activo` a `Inactivo` y posteriormente lo vuelve a cambiar a `Activo`.
* **Entonces** el sistema persiste cada cambio de estado conservando su número y posición en el croquis, actualiza el contador de asientos activos del bus en tiempo real y registra cada acción en la auditoría.

**CA-139: Impedir dejar un bus con menos de 10 asientos activos**
* **Dado** que un bus de la cooperativa cuenta exactamente con `10` asientos activos en la vista "Gestionar asientos".
* **Cuando** el Administrador de Cooperativa intenta desactivar otro asiento activo.
* **Entonces** el sistema impide la desactivación (tanto en interfaz como en backend), mantiene los `10` asientos activos y muestra un mensaje indicando que el bus requiere un mínimo de `10` asientos activos y recomendando desactivar el bus por completo si se necesita inhabilitar más asientos.

**CA-140: Ajustar la estructura y capacidad de asientos desde Editar Bus sin turnos ni reservas asociadas**
* **Dado** que existe un bus de la cooperativa sin turnos ni reservas asociadas, con asientos en estado `Activo` y eventualmente algunos en estado `Inactivo`.
* **Cuando** el Administrador de Cooperativa abre «Editar bus», modifica tipo, capacidad o distribución por piso (tipo `ESTANDAR` con `40–45` asientos o `DOBLE_PISO` con `43–64` y primer piso entre `12` y `16` asignando la diferencia al segundo, conservando al menos `10` asientos activos tras el cambio) y confirma.
* **Entonces** el sistema actualiza el tipo y la distribución, conserva el estado `Activo`/`Inactivo` previo de los asientos que permanecen actualizando su piso según corresponda, agrega los asientos secuenciales faltantes como `Activo` o elimina los excedentes del final, actualiza el total y registra la operación en auditoría.

**CA-141: Bloquear el ajuste de estructura y capacidad de un bus que ya tiene turnos o reservas asociadas**
* **Dado** que existe un bus de la cooperativa que ya cuenta con al menos un turno o reserva asociada.
* **Cuando** el Administrador de Cooperativa abre «Editar bus» e intenta modificar el tipo, la capacidad o la distribución por piso, incluso si el turno o reserva ha finalizado o fue cancelado.
* **Entonces** el sistema mantiene esos datos en modo solo lectura en la interfaz y rechaza su modificación desde el backend.

---

## Verificaciones cubiertas únicamente con pruebas unitarias (sin caso de prueba manual)

* Acceso con rol `ADMIN_COOPERATIVA` incluso si el usuario tiene otros roles; rechazo HTTP 403 si carece de ese rol (RN-17.1, RN-18.1).
* Rechazo desde el backend con HTTP 403 cuando un `ADMIN_COOPERATIVA` intenta consultar, editar, cambiar estado o gestionar asientos de un bus perteneciente a otra cooperativa (RN-17.1, RN-18.1).
* Rechazo desde el backend con HTTP 403 ante cualquier operación de escritura sobre buses o asientos cuando la cooperativa del usuario está desactivada, conservando los datos en solo lectura (RN-17.1, RN-18.1).
* Normalización en backend de la placa (recorte de espacios y conversión a mayúsculas) y unicidad global respaldada por índice único en PostgreSQL, así como unicidad de `numero_bus` por cooperativa respaldada por restricción única compuesta (RN-17.2).
* Atomicidad transaccional del registro por lote (hasta `30` buses): si una fila falla validación de formato, rango, distribución de primer piso, límite de secuencia (`<= 999`) o unicidad (contra base de datos o dentro del mismo lote), no se persiste ningún bus ni asiento parcial (RN-17.3).
* Validación en backend de transiciones de estado del bus (`EN_SERVICIO`, `EN_REPOSO`, `INACTIVO`), exigiendo estado destino operativo válido (`EN_SERVICIO` o `EN_REPOSO`) al reactivar desde `INACTIVO`, y permitiendo pasar a `EN_REPOSO` sin afectar turnos ya asignados (RN-17.4).
* Bloqueo en backend del cambio de tipo, capacidad o distribución por piso cuando el guard reporta cualquier asociación histórica, preservación del estado `Activo`/`Inactivo` de asientos retenidos al ajustar estructura, validación del mínimo de `10` asientos activos tanto al desactivar asientos como al reducir capacidad, y rechazo de edición directa del número de asiento (RN-17.5, RN-18.2, RN-18.3, RN-18.4).
* Invocación al enlace documentado `TripReservationGuard` al desactivar un bus (validada con guard simulado) y registro completo en auditoría (`BUSES`) para operaciones exitosas, rechazadas y fallidas, sin datos sensibles (RN-17.6, RN-17.8, RN-18.5).
* Búsqueda por número de bus o placa, filtros por estado y tipo de bus, rangos y límites de los campos, unicidad de números y placas, placa de buses inactivos, secuencia inicial del lote y distribución por piso (RN-17.2, RN-17.3, RN-17.7).
* Consulta propia permitida en modo solo lectura con cooperativa desactivada; baja bloqueada durante un turno en curso cuando se integre Turnos; auditoría de lote revertido sin eventos de éxito parciales.

## Integración futura con Turnos y Reservas (pendiente)

* La programación habitual usa buses `EN_SERVICIO`; los buses `EN_REPOSO` pueden reemplazarlos incluso sin cambiar la hora. Verificar solapamientos durante todo el intervalo entre salida y llegada estimada, también para reemplazos, sin margen adicional en el prototipo.
* Al resolver un turno afectado, el reemplazo disponible debe tener capacidad total igual o mayor que el bus original y suficientes asientos activos para todas las reservas vigentes. Si no existe uno elegible, sugerir la cancelación.
* Mostrar una vista previa de las reservas: conservar primero los números disponibles y reasignar los restantes a los números libres más altos. Revalidar al confirmar y aplicar el cambio completo. Al cancelar un turno, advertir, cancelar sus reservas vigentes y notificar a los pasajeros.
* Si un asiento dañado tiene reservas futuras, desactivarlo para nuevas reservas (respetando el mínimo de `10` asientos activos del bus); el administrador reasigna cada reserva a un asiento disponible del mismo turno o, si no existe, la cancela por el inconveniente. Notificar al pasajero en ambos casos.
* La edición de estructura y la asignación de turnos bloquean la misma fila del bus (`FOR UPDATE`) y verifican el historial y la elegibilidad durante la transacción.
