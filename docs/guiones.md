# Guiones de los videos · Equipo 4

**Antes de grabar:**
- Sistema abierto: el enlace del servidor de Nicolás o `http://localhost:8080` en tu PC.
- Pestañas: aplicación · Swagger (`/api/docs`) · Grafana · GitHub (repositorio y pestaña *Actions*).
- Unos minutos antes, generar tráfico para que Grafana tenga datos.
- Grabar con Win+Alt+R, o con Meet/Discord compartiendo pantalla si hablan los tres.
- **Nunca mostrar el archivo `.env` ni las contraseñas en pantalla.**
- Los 3 videos los graba y narra un solo integrante (acordado con la docente), con OBS: pantalla y cámara para el pitch.

---

## VIDEO 1 · PITCH EJECUTIVO (máximo 2 minutos)
Audiencia: el mandante, no técnico. Tono simple, sin siglas.

**[PANTALLA: mapa de la aplicación]**
"Cada verano, la Región de Valparaíso enfrenta incendios forestales que llegan hasta las ciudades. Hoy, para decidir dónde prevenir, los equipos deben revisar por separado el clima, el estado de la vegetación y el terreno. Eso toma tiempo, justo cuando más falta hace."

**[PANTALLA: elegir Quilpué y presionar "Calcular riesgo"]**
"Por eso creamos un sistema que, en segundos, clasifica el riesgo de incendio de cada comuna en bajo, medio, alto o extremo. Usa el clima real del momento y un modelo de inteligencia artificial."

**[PANTALLA: resultado, recomendación y "¿Por qué este resultado?"]**
"No es una caja negra: explica qué influyó más, por ejemplo una humedad muy baja, y recomienda qué hacer, como reforzar patrullajes o activar el protocolo preventivo."

**[PANTALLA: entrar como admin y mostrar el panel de alertas]**
"Cuando el riesgo es alto o extremo, el sistema genera una alerta automática para los jefes de brigada."

**[PANTALLA: panel de situación con el mapa coloreado]**
"Beneficia a CONAF, a SENAPRED y a los municipios: menos tiempo analizando datos y decisiones más rápidas y respaldadas."

**[PANTALLA: volver al mapa]**
"Hoy el sistema funciona de punta a punta y fue probado con 27 pruebas automáticas. El siguiente paso es entrenarlo con datos históricos reales de CONAF y llevarlo a la nube para toda la región."

---

## VIDEO 2 · MANUAL DE USUARIO (3 a 5 minutos)
Audiencia: el usuario final. Mostrar cada paso con calma.

**1. Acceso** *(pantalla de login)*
"Para usar el sistema, abra en su navegador la dirección entregada por el equipo. Ingrese su usuario y contraseña y presione Entrar. Hay dos perfiles: analista, que consulta el riesgo, y administrador, que además ve las alertas."

**2. Pantalla principal** *(recorrer con el cursor)*
"A la izquierda está el mapa con las comunas de la región. El color de cada punto indica su último nivel de riesgo: verde es bajo, amarillo medio, naranjo alto y rojo extremo. Abajo, el panel de situación muestra cuántas consultas y alertas hay, y cuántos casos extremos hubo en las últimas 24 horas."

**3. Hacer una consulta** *(elegir una comuna y presionar el botón)*
"Para consultar, elija una comuna en la lista o haga clic en ella en el mapa. Luego presione Calcular riesgo. El sistema obtiene automáticamente el clima actual de esa comuna."

**4. Simular un escenario** *(marcar "Ingresar variables manualmente")*
"Si quiere evaluar un escenario, por ejemplo un día de mucho calor, marque Ingresar variables manualmente, escriba la temperatura, la humedad, el viento y los días sin lluvia, y presione Calcular riesgo."

**5. Interpretar el resultado** *(señalar cada parte)*
"Arriba aparece el nivel de riesgo y qué tan seguro está el modelo. Debajo, una recomendación de qué hacer. Las barras muestran la probabilidad de cada nivel. Y en ¿Por qué este resultado? verá las variables que más influyeron: las marcadas en rojo aumentan el riesgo y las verdes lo reducen."

**6. Historial y alertas** *(bajar en el panel derecho)*
"El historial guarda las últimas consultas. Si entra como administrador, verá el panel de alertas con los riesgos altos y extremos."

**7. Mensajes frecuentes**
"Si aparece Credenciales inválidas, revise su usuario y contraseña. Demasiados intentos significa que debe esperar un minuto. Sesión expirada: la sesión dura 30 minutos, vuelva a ingresar. Y si dice Fuente meteorológica no disponible, use las variables manuales."

**8. Limitaciones** *(volver al mapa)*
"Recuerde: el sistema apoya la decisión, pero no reemplaza el criterio experto. El modelo fue entrenado con datos simulados y hoy cubre diez comunas."

---

## VIDEO 3 · CÁPSULA TÉCNICA (8 a 10 minutos)
Alternar la PPT (`presentacion_capsula/PPT_Capsula_Tecnica.pdf`) con el sistema real.

**Lámina 1: problema y objetivos (0:00–0:45)**
"Hola, soy Nicolás Morales, del Equipo 4. Nuestro sistema clasifica el riesgo de incendio forestal por comuna en la Región de Valparaíso, combinando clima real con variables del territorio y un modelo de IA. Los objetivos son: un modelo desplegable en una plataforma de IA como servicio, una API REST documentada, resultados interpretables, alertas asíncronas, seguridad y monitoreo. Aclaramos desde ya que el dataset de entrenamiento es sintético, basado en la regla 30-30-30 de CONAF."

**Lámina 2: arquitectura (0:45–2:00)**
"La arquitectura es de microservicios. El usuario entra por un balanceador Nginx que reparte la carga entre dos copias de la API, hechas en FastAPI. La API valida al usuario con JWT, obtiene el clima, consulta el servicio de IA, guarda el resultado en PostgreSQL con PostGIS y publica un evento en RabbitMQ. Un worker consume ese evento y genera la alerta. Prometheus y Grafana monitorean todo. Respecto a EP2, cambiamos Redis Streams por RabbitMQ, como pide esta evaluación."

**Pantalla: terminal y GitHub (2:00–3:00)**
*(mostrar `docker compose ps` y la estructura del repositorio)*
"Estos son los once contenedores corriendo. En este video los muestro en mi equipo; para la demostración en vivo usamos un servidor propio: un notebook con Ubuntu Server de 16 GB, con exactamente la misma configuración. El diseño apunta a AWS: entrenamiento y endpoint en SageMaker, servidor en EC2 y monitoreo en CloudWatch. Está implementado en scripts, en la carpeta deployment/aws, pero no pudimos ejecutarlo porque no tuvimos acceso a una cuenta AWS. Por eso lo desplegamos en un servidor propio con el mismo Docker Compose, y el servicio de IA cambia a SageMaker con una sola variable. Elegimos SageMaker por rendimiento, porque escala solo; por costo, porque el entrenamiento se paga por segundos; y por flexibilidad, porque podemos cambiar de modelo sin tocar la API."

**Lámina 4 + archivo model/README.md: modelo y métricas (3:00–4:30)**
"El modelo es un Random Forest de 150 árboles, entrenado con 20 000 filas y seis variables: temperatura, humedad, viento, días sin lluvia, vegetación y pendiente. Obtiene un accuracy de 0,87 y un F1 macro de 0,82, con validación cruzada de 0,83. Atendiendo la retroalimentación de EP2, reforzamos la validación: lo comparamos con tres modelos de referencia y lo probamos con un dataset independiente, donde mantiene 0,87. Encontramos una limitación: detecta los casos extremos con un recall de 0,65, menos que una regresión logística. Es nuestra principal oportunidad de mejora. Para la interpretabilidad, cada variable se reemplaza por su valor típico y se mide cuánto cambia la probabilidad."

**Pantalla: Swagger (4:30–5:45)**
*(Authorize → POST /api/v1/riesgo → Execute)*
"Aquí está la API documentada con OpenAPI. Me autentico y envío una consulta. La respuesta trae el nivel, las probabilidades, la explicación y la recomendación, con código 200. Si no envío token, la respuesta es 401; si un analista intenta ver las alertas, 403; y si los datos están fuera de rango, 422."

**Pantalla: terminal con pytest o GitHub Actions (5:45–6:45)**
"Tenemos 27 pruebas automatizadas: unitarias del modelo y la seguridad, de integración del servicio de IA, y funcionales e interoperabilidad, por ejemplo que un evento viaje de la API a RabbitMQ y termine en una alerta. Todas se ejecutan en GitHub Actions en cada cambio: lint, pruebas, construcción y pruebas sobre el sistema completo."

**Pantalla: Grafana con tráfico (6:45–7:45)**
"Hicimos pruebas de carga con Locust. En local: p50 de 56 milisegundos, p95 de 73 y p99 de 100, con 23 solicitudes por segundo y cero errores. Por internet, a través de HTTPS, el p95 fue de 130 milisegundos, también sin errores. Aquí se ve el tráfico repartido entre las dos réplicas, la latencia y el uso de CPU y memoria."

**Pantalla: seguridad (7:45–8:45)**
*(cerrar sesión → 401; analista → 403; muchos intentos de login → 429)*
"En seguridad aplicamos JWT con sesiones de 30 minutos, roles, contraseñas cifradas con bcrypt, una clave interna entre la API y el servicio de IA, límite de intentos y cabeceras de seguridad. El acceso es por HTTPS, con HSTS y redirección desde HTTP."

**Lámina 6: estado y cierre (8:45–9:45)**
"En resumen: implementamos y probamos el flujo completo, la interpretabilidad, RabbitMQ, la seguridad, el monitoreo y el CI/CD. Quedan pendientes ejecutar el despliegue en AWS, entrenar con datos reales de CONAF y pasar a una arquitectura multi-zona. El costo estimado del prototipo en AWS es de unos 78 dólares al mes. Gracias."

---

## PRESENTACIÓN EN VIVO · 01/12 (15 minutos, sin PowerPoint)
- **Pitch (2 min):** el mismo texto del video 1, en vivo.
- **Demo (10 min):** login como analista → consulta con clima real → escenario manual extremo (33 °C, 20 %, 38 km/h, 45 días) → entrar como admin y ver la alerta → historial → Swagger → Grafana → Nicolás ejecuta `docker compose stop api-1` y el sistema sigue respondiendo → `docker compose start api-1`.
- **Cierre (3 min):** logros, limitaciones (datos sintéticos, AWS no ejecutado por falta de cuenta, un solo servidor) y continuidad.

### Preguntas probables (defensa)
| Pregunta | Respuesta corta |
|---|---|
| ¿Por qué RabbitMQ y no Kafka? | Menos de 50 eventos por segundo: RabbitMQ da colas durables, ack y cola de mensajes muertos con menos costo y operación. |
| ¿Por qué SageMaker? | Plataforma administrada: entrenamiento por segundos, endpoint que escala solo, métricas del modelo; el contrato JSON permite cambiar de modelo sin tocar la API. |
| ¿Por qué no está en AWS? | Ningún integrante tenía acceso a AWS Academy y el banco rechazó la tarjeta en una cuenta personal. Los scripts están listos; lo desplegamos en un servidor Ubuntu propio con el mismo Docker Compose. |
| ¿Qué pasa si cae el modelo en SageMaker? | El servicio de IA responde con el modelo local y lo registra como métrica. |
| ¿Cómo validaron el modelo? | Prueba 80/20, validación cruzada k = 5, métricas por clase, comparación con 3 modelos de referencia, dataset independiente y prueba de robustez. |
| ¿El modelo sirve en la realidad? | Aún no: está entrenado con datos sintéticos; hay que reentrenarlo con históricos de CONAF. |
| ¿Cómo se interpreta un resultado? | Cada variable se reemplaza por su valor típico y se mide cuánto cambia la probabilidad del nivel predicho. |
| ¿Cómo escala? | Más réplicas de la API tras el balanceador (HPA en EKS) y auto-scaling del endpoint; medido: 23 solicitudes por segundo sin errores en un servidor. |
