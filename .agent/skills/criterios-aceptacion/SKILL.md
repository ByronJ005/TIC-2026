---
name: criterios-aceptacion
description: Redacta o revisa criterios de aceptación de requisitos y escenarios BDD, diferenciando las reglas generales de los datos concretos de los casos de prueba.
---

# Criterios de aceptación

Al redactar o revisar criterios de aceptación, consulta el requisito y sus reglas de negocio y conserva el formato y la numeración del documento. Expresa cada escenario mediante condiciones y resultados observables, verificables y coherentes con esas reglas; usa Dado/Cuando/Entonces cuando el documento emplee BDD.

## Regla de redacción

- Describe los datos de entrada por sus propiedades o clases: valor válido o inválido, rango permitido, formato, precisión, unicidad, estado o relación con otros datos. No uses valores arbitrarios concretos ni nombres de ejemplo como datos del escenario; resérvalos para los casos de prueba.
- Conserva los límites, inclusividad, exclusiones, unidades, incrementos y precisión que sean parte de la regla de negocio. Un mínimo, un máximo, un múltiplo o un valor excluido no es un dato de prueba arbitrario. Describe también las condiciones fuera de rango cuando corresponda.
- Conserva los valores literales que forman parte del comportamiento requerido, como roles, estados, códigos de respuesta, etiquetas y mensajes exigidos. No agregues ejemplos de datos a un mensaje; si el texto exacto ya está definido y contiene ejemplos, señala la inconsistencia para decidir su cambio sin modificar silenciosamente el requisito.
- Para relaciones entre datos, usa formulaciones como «el mismo nombre» o «un nombre existente en otra cooperativa», en lugar de inventar nombres. Para cálculos, describe la operación, el redondeo y el resultado esperado de forma general, sin introducir cifras de muestra.
- No inventes rangos ni reglas ausentes. Si una condición necesaria es ambigua, identifícala y solicita aclaración cuando no pueda resolverse con el contexto. No conviertas un ejemplo de prueba en una restricción de negocio.
- En casos de prueba sí se pueden seleccionar valores concretos representativos, incluidos límites y valores inválidos, vinculándolos al criterio correspondiente. Mantén separados los criterios y los datos de prueba.

## Ejemplos

- En vez de «ingresa 1.90», escribe «ingresa un precio dentro del rango permitido y múltiplo del incremento establecido», incluyendo los límites y el incremento cuando estén definidos.
- En vez de «registra Tarifa VIP y vuelve a registrar Tarifa VIP», escribe «intenta registrar una tarifa con el mismo nombre que una existente en su cooperativa».
- En vez de una cadena de importes calculados, escribe «muestra el precio calculado y el precio resultante redondeado hacia arriba al múltiplo permitido».

Al revisar, identifica los criterios con ejemplos concretos, distingue estos de los valores normativos y propone o aplica correcciones sin alterar el comportamiento requerido ni los casos de prueba, salvo que se solicite.
