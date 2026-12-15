# Especificación de Requisitos - Módulo de Cooperativas

**Módulo:** Cooperativas  
**Submódulo:** 09 - Búsqueda y visualización de turnos  

---

## Convenciones del Submódulo

* **Reutilización y acceso público de solo lectura:** este submódulo reutiliza las entidades ya implementadas (`Cooperativa`, `Frequency`, `Route`, `RouteStop`, `Trip`, `TripSeat`, `Bus` y `Locality`) sin requerir nuevas tablas en base de datos. Sus endpoints `GET` de consulta pública utilizan DTOs públicos (sin exponer `ruc`, administradores ni motivos internos de bloqueo) y no requieren autenticación, dejando preparada la consulta para una futura página pública y evitando conflictos cuando un usuario combina el rol inamovible `PASAJERO` con otros roles (como `ADMIN_COOPERATIVA`).
* **Ubicación en interfaz:** reemplaza la vista provisional de **"Reservas"** (`/dashboard/reservas`) organizándola en tres pestañas: **`Reservar`**, **`Historial`** *(pendiente del módulo de Reservas)* y **`Cooperativas`**. Dentro de **`Reservar`** se presenta el breadcrumb de progreso: **`1. Salidas`** → **`2. Asientos`** → **`3. Ocupantes y confirmación`** *(paso 3 pendiente del módulo de Reservas)*. La vista de confirmación en ventanilla para `SECRETARIA_COOPERATIVA` se incorporará en el módulo de Reservas.
* **Zona horaria y estado efectivo:** las consultas evalúan siempre el estado efectivo del turno en hora de Ecuador (`America/Guayaquil`, UTC-5) y la ventana vigente de venta en línea (`can_sell_online`).
* **Datos reales:** las tarjetas, detalles y encabezados muestran únicamente atributos reales existentes en los modelos (`bus_number`, `plate`, `bus_type`, `brand`, `service_category`, `distance_km`, `estimated_time_minutes`, `current_price`, `surcharge_percentage`); los atributos de amenidades adicionales del prototipo de referencia (`code.html`) quedan fuera de alcance para una evolución futura del registro de buses.
* **Estrategia de pruebas:** las verificaciones transversales de acceso público sin sesión, compatibilidad con roles combinados, omisión de campos internos en DTOs públicos y precisión matemática del redondeo se cubren mediante pruebas unitarias y de integración automatizadas; los criterios de aceptación de este documento se concentran en los flujos funcionales observables para la matriz de casos de prueba.

---

## RF-11: Visualización de información de cooperativas

**Prioridad:** Media  
**Descripción:** El sistema debe permitir a todos los usuarios visualizar información pública de las cooperativas activas registradas desde la pestaña **"Cooperativas"** dentro de **"Reservas"** (`/dashboard/reservas`), consultar sus frecuencias activas en un modal y saltar directamente a la búsqueda de turnos filtrada por la frecuencia seleccionada.

### Reglas de Negocio Específicas
* **RN-11.1 (Acceso y DTO Público):**
  * La consulta `GET` de cooperativas y de sus frecuencias activas es de solo lectura, no requiere autenticación y retorna únicamente cooperativas en estado activo (`is_active = true`) con sus datos públicos (`id`, `name`, `address`, `phone`, `logo_url`), omitiendo información administrativa (`ruc`, lista de administradores).
  * No filtra por `current_user.cooperativa_id`, de modo que un usuario con roles combinados (`ADMIN_COOPERATIVA` + `PASAJERO`) visualiza todas las cooperativas activas del terminal.
* **RN-11.2 (Presentación en Tarjetas):**
  * En la pestaña **"Cooperativas"** cada cooperativa activa se presenta en una tarjeta donde el **logo** es el elemento visual protagonista (mostrando un respaldo iconográfico del sistema si la cooperativa no tiene logo cargado), acompañado del nombre, dirección y teléfono de contacto.
  * Si no existen cooperativas activas registradas, se muestra un mensaje informativo de estado vacío.
* **RN-11.3 (Modal de Frecuencias y Salto a Reserva):**
  * Al seleccionar una cooperativa se abre un modal con el listado de sus frecuencias en estado `ACTIVA` sobre rutas activas (mostrando ruta origen–destino, horario fijo o intervalo, días de operación y categoría `NORMAL` / `VIP`), junto con el botón **"Reservar"** en cada frecuencia.
  * Si la cooperativa no posee frecuencias activas, el modal informa dicha situación de forma clara.
  * Al pulsar **"Reservar"** sobre una frecuencia, el sistema cierra el modal, cambia a la pestaña **"Reservar"** (paso `1. Salidas`), preselecciona el **origen** y **destino** de la ruta de la frecuencia, establece como fecha la fecha actual (si la frecuencia opera hoy) o el próximo día válido según sus días de operación, activa el filtro de la cooperativa seleccionada y ejecuta la búsqueda automáticamente.

### Criterios de Aceptación (Escenarios BDD)

**CA-160: Visualizar tarjetas de cooperativas activas y consultar sus frecuencias**
* **Dado** que existen cooperativas activas (algunas con frecuencias activas y al menos una sin frecuencias activas) y cooperativas inactivas registradas en el sistema.
* **Cuando** el usuario accede a la pestaña **"Cooperativas"** dentro de **"Reservas"** y selecciona una cooperativa con frecuencias activas y luego una sin frecuencias activas.
* **Entonces** el listado muestra únicamente las cooperativas activas en tarjetas destacando el logo (o su respaldo visual si no posee logo) junto al nombre, dirección y teléfono sin exponer datos administrativos; al abrir el modal de la primera cooperativa se listan sus frecuencias activas con ruta, horario/intervalo, días, categoría y botón **"Reservar"**, y en la segunda se muestra un mensaje informativo indicando que no dispone de frecuencias activas.

**CA-161: Iniciar búsqueda de turnos desde una frecuencia de cooperativa**
* **Dado** que el usuario visualiza el modal de frecuencias activas de una cooperativa en la pestaña **"Cooperativas"**.
* **Cuando** pulsa el botón **"Reservar"** en una frecuencia activa.
* **Entonces** el sistema cierra el modal, redirige a la pestaña **"Reservar"** en el paso **`1. Salidas`**, precarga el origen y destino de la ruta de la frecuencia, selecciona la fecha actual si corresponde a los días de operación de la frecuencia o el próximo día válido en caso contrario, aplica el filtro de esa cooperativa y ejecuta automáticamente la búsqueda de turnos.

---

## RF-22: Búsqueda de turnos

**Prioridad:** Alta  
**Descripción:** El sistema debe permitir a los pasajeros buscar turnos disponibles por origen, destino y fecha desde el paso **`1. Salidas`** de la pestaña **"Reservar"**, mostrando los resultados elegibles en orden cronológico con identificación distintiva por cooperativa, filtro rápido por operadora, tarifa referencial y efectiva, y acceso al detalle y al croquis de asientos.

### Reglas de Negocio Específicas
* **RN-22.1 (Formulario, Catálogo de Localidades y Validaciones):**
  * Al ingresar directamente a la pestaña **"Reservar"** (sin provenir de RF-11), el formulario inicia sin resultados ejecutados hasta que el usuario ingrese criterios válidos y pulse **"Buscar"**.
  * Los selectores de **Origen** y **Destino** cargan todo el catálogo de localidades disponibles del sistema (permitiendo intercambiar origen y destino).
  * El campo **Fecha** es obligatorio y no permite seleccionar fechas anteriores a la fecha actual en hora Ecuador (`fecha >= hoy`).
  * **Origen** y **Destino** son obligatorios y deben ser distintos (`origin_id != destination_id`); el sistema valida estas condiciones tanto en el formulario como en el backend indicando el motivo de error.
* **RN-22.2 (Criterios de Elegibilidad y Ordenamiento de Turnos):**
  * La búsqueda compara únicamente coincidencia exacta entre el `origin_id` y `destination_id` de la ruta del turno (no incluye paradas intermedias como criterios de búsqueda).
  * Solo se retornan turnos que cumplan simultáneamente: estado efectivo `PROGRAMADO`, bus asignado (`bus_id IS NOT NULL`), cooperativa activa, ruta activa y no suspendida efectivamente, fecha local igual a la fecha consultada y ventana de venta en línea abierta (`can_sell_online = true`).
  * Los resultados se devuelven siempre en **orden cronológico ascendente** por hora de salida (`departure_at ASC`).
* **RN-22.3 (Tarifas, Categoría y Datos Reales del Turno):**
  * Cada tarjeta de resultado identifica distintivamente a la cooperativa y muestra datos reales del turno y la unidad: hora de salida, hora estimada de llegada, duración estimada, distancia en kilómetros, origen y destino, número de unidad, tipo de bus (`ESTANDAR` o `DOBLE_PISO`), marca (si existe), categoría (`NORMAL` o `VIP`) y asientos libres sobre capacidad total.
  * **Cálculo de tarifa:** muestra la tarifa referencial/general (`route.current_price`) y el precio efectivo calculado del turno. Cuando el turno posee recargo porcentual vigente (`surcharge_percentage`), el precio efectivo se calcula como `precio_base * (1 + recargo / 100)` redondeado al múltiplo de `$0.05`. Si la ruta no tiene `current_price` configurado, muestra la etiqueta **`"Tarifa por confirmar"`**.
* **RN-22.4 (Filtro por Operadora, Turnos Agotados y Estado Vacío):**
  * Sobre los resultados devueltos se presenta una barra de filtro rápido por cooperativa (*Todas* y cada cooperativa presente en los resultados).
  * Los turnos elegibles cuyo conteo de asientos disponibles sea `0` permanecen visibles en el listado en estado deshabilitado con la etiqueta **`"Agotado"`** y con el botón **"Seleccionar asientos"** deshabilitado.
  * Si ningún turno cumple los criterios de búsqueda, el sistema muestra un mensaje claro indicando que no se encontraron coincidencias para el origen, destino y fecha consultados.

### Criterios de Aceptación (Escenarios BDD)

**CA-162: Buscar turnos elegibles en orden cronológico, visualizar tarifas y filtrar por cooperativa**
* **Dado** que existen turnos elegibles (estado efectivo `PROGRAMADO`, con bus asignado, cooperativa activa, ruta activa no suspendida y ventana de venta en línea abierta) de distintas cooperativas para una misma combinación de origen, destino y fecha vigente (`>= hoy`), incluyendo turnos en categoría `NORMAL`, `VIP` con recargo porcentual y una ruta sin precio configurado, así como turnos no elegibles (sin bus, cancelados, fuera de ventana en línea o de ruta suspendida).
* **Cuando** el usuario selecciona ese origen, destino y fecha en el paso **`1. Salidas`**, ejecuta la búsqueda y posteriormente utiliza los chips de filtro por cooperativa.
* **Entonces** el sistema retorna únicamente los turnos elegibles en orden cronológico ascendente por hora de salida, mostrando datos reales del turno y unidad, la tarifa referencial y el precio efectivo calculado (base más recargo redondeado al múltiplo de `$0.05`, o **`"Tarifa por confirmar"`** cuando la ruta carece de precio) junto con la categoría (`NORMAL` / `VIP`), y al seleccionar una cooperativa en el filtro restringe la lista únicamente a sus turnos.

**CA-163: Mostrar turnos agotados deshabilitados y mensaje claro sin coincidencias**
* **Dado** que el usuario se encuentra en el paso **`1. Salidas`** de la pestaña **"Reservar"**.
* **Cuando** consulta una combinación válida de origen, destino y fecha donde existe al menos un turno elegible con `0` asientos disponibles, y posteriormente realiza una búsqueda válida para una combinación sin turnos elegibles.
* **Entonces** en el primer caso el turno sin cupo se muestra deshabilitado con la etiqueta **`"Agotado"`** y el botón **"Seleccionar asientos"** inhabilitado; en el segundo caso el sistema muestra un mensaje claro de estado vacío indicando que no se encontraron turnos disponibles para los criterios ingresados.

**CA-164: Validar origen distinto de destino y fecha válida al buscar turnos**
* **Dado** que el usuario se encuentra en el buscador de turnos del paso **`1. Salidas`**.
* **Cuando** intenta buscar omitiendo algún campo obligatorio, seleccionando el mismo valor para origen y destino, o enviando una fecha anterior a la fecha actual en hora Ecuador.
* **Entonces** el sistema impide ejecutar la consulta (y el backend rechaza cualquier solicitud inválida con HTTP `422`) mostrando un mensaje claro sobre la regla incumplida.

---

## RF-23: Visualización de turnos

**Prioridad:** Alta  
**Descripción:** El sistema debe permitir a los pasajeros consultar en un modal el detalle completo de cualquier turno listado tras una búsqueda, incluyendo origen, destino, fecha y hora de salida y llegada estimada, paradas intermedias de la ruta y acceso directo al croquis de asientos.

### Reglas de Negocio Específicas
* **RN-23.1 (Información del Modal de Detalle):**
  * Cada tarjeta de resultado de RF-22 incluye un botón para ver el detalle del turno, el cual abre un modal con: origen, destino, fecha y hora de salida, fecha y hora de llegada estimada, duración, distancia, cooperativa, unidad y tipo de bus, categoría y tarifa, y la secuencia ordenada de ciudades intermedias por las que pasa la ruta (`RouteStop` ordenado por `stop_order`).
  * Cuando la ruta del turno no tiene paradas intermedias registradas, el modal muestra explícitamente el texto **`"Ruta directa (sin paradas intermedias)"`**.
* **RN-23.2 (Acción desde el Modal):**
  * El modal incluye el botón **"Seleccionar asientos"** (habilitado si el turno tiene asientos disponibles y deshabilitado si está **`"Agotado"`**). Al pulsarlo, cierra el modal y navega al paso **`2. Asientos`** (RF-24) para ese turno.

### Criterios de Aceptación (Escenarios BDD)

**CA-165: Consultar el detalle de un turno**
* **Dado** que el usuario visualiza los resultados de una búsqueda de turnos.
* **Cuando** pulsa el botón **"Ver detalle"** en la tarjeta de un turno.
* **Entonces** se abre un modal que muestra el origen, el destino, la fecha y hora de salida, la fecha y hora estimadas de llegada, la duración, la distancia, la cooperativa, el número de unidad, el tipo de bus, la categoría y la tarifa del turno seleccionado. Si la ruta tiene paradas intermedias, el modal las muestra en el orden del recorrido. Si no las tiene, muestra el mensaje **"Ruta directa (sin paradas intermedias)"**.

---

## RF-24: Visualización de croquis de asientos disponibles

**Prioridad:** Alta  
**Descripción:** El sistema debe permitir a los pasajeros visualizar, en el paso **`2. Asientos`** del breadcrumb, el croquis de asientos del bus asignado a un turno determinado (de uno o dos pisos) diferenciando mediante colores y leyenda el estado de cada asiento.

### Reglas de Negocio Específicas
* **RN-24.1 (Estructura del Paso 2 y Navegación):**
  * Al pulsar **"Seleccionar asientos"** desde una tarjeta (RF-22) o desde el modal de detalle (RF-23), la interfaz avanza al paso **`2. Asientos`** del breadcrumb mostrando: un encabezado resumen del turno (cooperativa, unidad, tipo de bus, marca/placa si existe, origen → destino, salida, duración estimada, tarifa efectiva y categoría), la leyenda de estados, el croquis por piso (`ESTANDAR`: un piso; `DOBLE_PISO`: piso 1 y piso 2 reutilizando la distribución física del bus) y el botón **"Volver a salidas"**.
  * El breadcrumb permite regresar al paso **`1. Salidas`** conservando los criterios y resultados previos; el paso **`3. Ocupantes y confirmación`** permanece inhabilitado/pendiente hasta el módulo de Reservas.
* **RN-24.2 (Mapeo de Estados y Paleta Visual):**
  * Cada asiento del inventario del turno (`TripSeat`) se representa con su número de asiento y un estilo semántico diferenciado compatible con modo claro y oscuro:
    * **`DISPONIBLE`:** verde suave (etiqueta *Disponible*).
    * **`RESERVADO`:** rojo suave (etiqueta *Reservado*).
    * **`VENDIDO`:** gris neutro / superficie atenuada (etiqueta *Confirmado*).
    * **`BLOQUEADO`:** atenuado y deshabilitado con la etiqueta **`"No disponible"`**, sin exponer al pasajero el motivo interno (`block_reason`) ni el origen del bloqueo.
* **RN-24.3 (Alcance de Solo Visualización en este Submódulo):**
  * En este submódulo el croquis opera en **modo de solo visualización**: la selección/deselección interactiva de asientos, el panel lateral de resumen de selección, el aviso de no bloqueo previo y la transición al paso **`3. Ocupantes y confirmación`** quedan reservados para el módulo de Reservas.

### Criterios de Aceptación (Escenarios BDD)

**CA-166: Visualizar el croquis de asientos por piso con estados diferenciados y retornar a salidas**
* **Dado** que existen turnos elegibles con bus asignado (uno de tipo `ESTANDAR` de un piso y otro de tipo `DOBLE_PISO` de dos pisos) cuyo inventario de asientos incluye asientos en estados `DISPONIBLE`, `RESERVADO`, `VENDIDO` y `BLOQUEADO`.
* **Cuando** el usuario pulsa **"Seleccionar asientos"** para ingresar al paso **`2. Asientos`** y luego utiliza **"Volver a salidas"** o el breadcrumb para regresar al paso **`1. Salidas`**.
* **Entonces** el sistema muestra el encabezado resumen con los datos reales del turno, la leyenda de estados y el croquis distribuido por piso (uno o dos pisos según el tipo de bus) diferenciando visualmente cada asiento: verde suave para `DISPONIBLE`, rojo suave para `RESERVADO`, gris neutro para `VENDIDO` (*Confirmado*) y estilo atenuado con etiqueta **`"No disponible"`** para `BLOQUEADO` (sin exponer motivos internos de bloqueo), en modo solo visualización sin habilitar la reserva ni el paso **`3. Ocupantes y confirmación`**; al volver a salidas retorna a los resultados previos de búsqueda.

---

## Integración y Alcance Pendiente (Módulo de Reservas)

* **Módulo de acceso por rol (`module-access-by-role`):** actualizar la especificación para reflejar que **"Reservas"** (`/dashboard/reservas`) presenta su interfaz operativa de búsqueda y visualización y deja de mostrar la vista provisional en construcción.
* **Módulo de Reservas (siguiente submódulo):** selección/deselección interactiva de asientos con resumen lateral, paso **`3. Ocupantes y confirmación`**, pestaña **`Historial`** del pasajero y flujo de búsqueda/confirmación en ventanilla para `SECRETARIA_COOPERATIVA`.
* **Evolución futura (fuera de alcance):** atributos adicionales del bus (WiFi, aire acondicionado, puertos USB, chasis) y página pública (landing page) consumiendo los endpoints públicos implementados en este submódulo.


**CA-166: Visualizar el croquis de asientos por piso con estados diferenciados y retornar a salidas**
* **Dado** que existen turnos elegibles con bus asignado (uno de tipo `ESTANDAR` de un piso y otro de tipo `DOBLE_PISO` de dos pisos) cuyo inventario de asientos incluye asientos en estados `DISPONIBLE`, `RESERVADO`, `VENDIDO` y `BLOQUEADO`.
* **Cuando** el usuario pulsa **"Seleccionar asientos"** para ingresar al paso **`2. Asientos`** y luego utiliza **"Volver a salidas"** o el breadcrumb para regresar al paso **`1. Salidas`**.
* **Entonces** el sistema muestra el encabezado resumen con los datos reales del turno, la leyenda de estados y el croquis distribuido por piso (uno o dos pisos según el tipo de bus) diferenciando visualmente cada asiento: verde suave para `DISPONIBLE`, rojo suave para `RESERVADO`, gris neutro para `VENDIDO` (*Confirmado*) y estilo atenuado con etiqueta **`"No disponible"`** para `BLOQUEADO` (sin exponer motivos internos de bloqueo), en modo solo visualización sin habilitar la reserva ni el paso **`3. Ocupantes y confirmación`**; al volver a salidas retorna a los resultados previos de búsqueda.

---

## Integración y Alcance Pendiente (Módulo de Reservas)

* **Módulo de acceso por rol (`module-access-by-role`):** actualizar la especificación para reflejar que **"Reservas"** (`/dashboard/reservas`) presenta su interfaz operativa de búsqueda y visualización y deja de mostrar la vista provisional en construcción.
* **Módulo de Reservas (siguiente submódulo):** selección/deselección interactiva de asientos con resumen lateral, paso **`3. Ocupantes y confirmación`**, pestaña **`Historial`** del pasajero y flujo de búsqueda/confirmación en ventanilla para `SECRETARIA_COOPERATIVA`.
* **Evolución futura (fuera de alcance):** atributos adicionales del bus (WiFi, aire acondicionado, puertos USB, chasis) y página pública (landing page) consumiendo los endpoints públicos implementados en este submódulo.
