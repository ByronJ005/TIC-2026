# Cooperative Fares Specification

## Purpose

Permite a cada cooperativa administrar su catálogo de tarifas propias, descuentos por convenio o perfil y recargos por servicio especial, expresadas en porcentaje y aisladas por cooperativa.

## Requirements

### Requirement: Acceso y pertenencia en tarifas de cooperativa
Solo `ADMIN_COOPERATIVA` de una cooperativa activa DEBE crear, editar y cambiar el estado de tarifas, únicamente sobre su cooperativa y validando la pertenencia en el backend. El acceso a tarifas de otra cooperativa DEBE responder HTTP 403.

#### Scenario: Tarifa de otra cooperativa
- **GIVEN** un `ADMIN_COOPERATIVA`
- **WHEN** intenta consultar o modificar por la API una tarifa de otra cooperativa
- **THEN** el backend responde HTTP 403 sin exponer ni modificar información

### Requirement: Registro de tarifas con ajuste porcentual automático
Cada tarifa DEBE tener nombre (máx. 80), tipo `DESCUENTO` o `RECARGO`, porcentaje positivo, indicador de verificación (por defecto `No`), condiciones opcionales (máx. 200) y estado `Activa` al crearse. El signo `-` o `+` se aplica automáticamente según el tipo.

#### Scenario: CA-119 Registrar tarifa de descuento
- **GIVEN** el administrador en la pestaña "Tarifas" pulsando "Nueva tarifa"
- **WHEN** ingresa "Convenio Universitario", tipo "Descuento", porcentaje `15`, marca "Requiere verificación", agrega condiciones y confirma
- **THEN** el sistema registra la tarifa "Activa", la muestra como `-15%` con etiqueta de verificación, muestra "Tarifa registrada exitosamente" y registra la auditoría

#### Scenario: CA-120 Registrar tarifa de recargo
- **GIVEN** el formulario de nueva tarifa
- **WHEN** ingresa "Servicio VIP", tipo "Recargo", porcentaje `25`, sin verificación y confirma
- **THEN** el sistema registra la tarifa "Activa", la muestra como `+25%` y muestra "Tarifa registrada exitosamente"

### Requirement: Rangos de porcentaje según el tipo
Un `DESCUENTO` DEBE estar entre `1%` y `100%` y un `RECARGO` entre `1%` y `200%`, con hasta 2 decimales, validado en frontend y backend.

#### Scenario: CA-121 Porcentaje fuera de rango
- **GIVEN** el formulario de una tarifa
- **WHEN** ingresa un descuento menor a `1` o mayor a `100`, o un recargo menor a `1` o mayor a `200`
- **THEN** el sistema impide guardar y muestra "El porcentaje de descuento debe estar entre 1% y 100%" o "El porcentaje de recargo debe estar entre 1% y 200%"

### Requirement: Unicidad del nombre por cooperativa
El nombre DEBE ser único dentro de la cooperativa sin distinguir mayúsculas ni espacios sobrantes, no puede quedar vacío y sigue reservado mientras la tarifa esté inactiva; otra cooperativa PUEDE usar el mismo nombre.

#### Scenario: CA-122 Nombre duplicado en la misma cooperativa
- **GIVEN** una tarifa "Servicio VIP" en la cooperativa
- **WHEN** intenta registrar "servicio vip"
- **THEN** el sistema impide el registro y muestra "Ya existe una tarifa con este nombre en su cooperativa"

#### Scenario: CA-123 Mismo nombre en otra cooperativa
- **GIVEN** que otra cooperativa tiene "Servicio VIP"
- **WHEN** el administrador registra "Servicio VIP" en la suya
- **THEN** el sistema registra la tarifa sin conflicto

### Requirement: Edición y baja lógica de tarifas
El administrador DEBE poder editar, desactivar y reactivar sus tarifas mediante baja lógica; las tarifas NO DEBEN eliminarse físicamente, las inactivas NO se aplican a nuevas reservas y toda edición o reactivación DEBE repetir las validaciones.

#### Scenario: CA-124 Editar, desactivar y reactivar
- **GIVEN** una tarifa propia "Activa"
- **WHEN** la edita con datos válidos y luego la desactiva y la reactiva confirmando cada acción
- **THEN** el sistema persiste cada cambio con los mensajes correspondientes y registra cada acción en auditoría

### Requirement: Cooperativa desactivada en tarifas
Con la cooperativa desactivada, la interfaz DEBE mostrar únicamente el mensaje "Cooperativa desactivada" y el backend DEBE rechazar toda escritura con HTTP 403, conservando la información.

#### Scenario: Escritura con cooperativa desactivada
- **GIVEN** una cooperativa desactivada
- **WHEN** su administrador intenta crear o editar una tarifa por la API
- **THEN** el backend responde HTTP 403 y no modifica información

### Requirement: Auditoría de tarifas de cooperativa
La creación, edición, activación y desactivación de tarifas DEBE registrarse en auditoría (módulo `PRECIOS_TARIFAS`), incluidos intentos rechazados o fallidos, con valores anterior y nuevo y sin datos sensibles.

#### Scenario: Registro de auditoría de tarifa
- **GIVEN** que el administrador crea o edita una tarifa
- **WHEN** la operación finaliza
- **THEN** se guarda un registro con usuario, rol, cooperativa, acción, entidad, resultado y valores anterior y nuevo

### Requirement: Notificación a pasajeros con reservas futuras al desactivar una tarifa
Al desactivar una tarifa propia de cooperativa (`is_active = false`), el sistema DEBE (SHALL) invocar el enlace documentado de reservas futuras para notificar (in-app y correo) a los pasajeros con reservas futuras vigentes (`RESERVADO` o `CONFIRMADO`) que seleccionaron dicha tarifa, sin cancelar sus reservas existentes. Si la tarifa es de tipo `RECARGO`, DEBE además limpiar su referencia en las frecuencias activas y en los turnos futuros que la usaban, de modo que operen con el precio general de la ruta, informando al administrador cuántas frecuencias y turnos quedaron sin recargo.

#### Scenario: CA-126 Desactivación de tarifa con reservas futuras (PENDIENTE)
- **GIVEN** una tarifa propia activa con pasajeros que tienen reservas futuras vigentes asociadas a ella
- **WHEN** el Administrador de Cooperativa confirma la desactivación de la tarifa
- **THEN** el sistema desactiva la tarifa, mantiene vigentes las reservas existentes y notifica a los pasajeros afectados mediante el enlace documentado

#### Scenario: Desactivar un recargo usado por frecuencias y turnos
- **GIVEN** una tarifa `RECARGO` referenciada por frecuencias activas y turnos futuros
- **WHEN** el Administrador de Cooperativa confirma su desactivación
- **THEN** las frecuencias activas y los turnos futuros quedan sin recargo y se informa el número de frecuencias y turnos afectados

#### Scenario: Boletos ya emitidos
- **GIVEN** reservas o boletos ya emitidos con ese recargo
- **WHEN** se desactiva la tarifa
- **THEN** conservan su monto congelado

### Requirement: Recordatorio documental para el módulo de Reservas
El diseño DEBE dejar declarado que, cuando se implemente el módulo de Reservas, al seleccionar tarifas con `requires_verification = true` o tarifas preferenciales nacionales del 50%, se deberá indicar al pasajero que presente documentación de respaldo en ventanilla; este recordatorio NO DEBE añadir interfaz adicional en el Submódulo 06.

#### Scenario: Alcance sin interfaz adicional de verificación en Submódulo 06
- **GIVEN** que aún no existe el módulo de Reservas
- **WHEN** el Administrador de Cooperativa registra una tarifa con verificación requerida
- **THEN** el sistema persiste el indicador sin exigir flujos documentales adicionales en este submódulo
