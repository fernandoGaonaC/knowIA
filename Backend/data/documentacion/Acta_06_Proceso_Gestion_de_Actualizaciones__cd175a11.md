ACTA DE FORMALIZACIÓN DE PROCESO
Acta N.º 006-2026
Proceso: Gestión de actualizaciones de aplicaciones móviles
Código del proceso PRC-GA-014 Fecha de la reunión 12 de noviembre de 2026
Versión del proceso 1.0 (inicial) Vigencia Desde el 01 de diciembre de 2026
|                   | Gabriela Nieto Castaño |     |       | Sala de innovación, piso 3 / |
| ----------------- | ---------------------- | --- | ----- | ---------------------------- |
| Dueño del proceso |                        |     | Lugar |                              |
|                   | Gerente de Producto    |     |       | videollamada                 |
1. Objetivo y alcance
Objetivo: estandarizar la forma en que se planifican, validan, entregan y publican las actualizaciones de las aplicaciones
móviles de la compañía, reduciendo errores en producción y tiempos de entrega. Alcance: aplica a todas las versiones
mayores y menores en iOS y Android, desde la aprobación del alcance hasta el monitoreo posterior al lanzamiento.
Quedan fuera las correcciones de emergencia, que siguen el procedimiento de incidentes críticos.
2. Etapas del proceso
| N.º Etapa | Actividad principal |     | Responsable | Plazo Entregable |
| --------- | ------------------- | --- | ----------- | ---------------- |
Definir alcance, prioridades y fecha
| 1 Planificación |     |     | Producto | 5 días Plan de versión |
| --------------- | --- | --- | -------- | ---------------------- |
objetivo de la versión
Construir funcionalidades y congelar el
| 2 Desarrollo |     |     | Ingeniería | 15 días Código congelado |
| ------------ | --- | --- | ---------- | ------------------------ |
código
Ejecutar pruebas funcionales, de
| 3 Pruebas (QA) |     |     | Calidad | 7 días Informe de pruebas |
| -------------- | --- | --- | ------- | ------------------------- |
regresión y de seguridad
|              | Revisar criterios de salida y firmar el |     | Comité de   |                                |
| ------------ | --------------------------------------- | --- | ----------- | ------------------------------ |
| 4 Aprobación |                                         |     |             | 2 días Acta de entrega         |
|              | acta de entrega                         |     | lanzamiento |                                |
| Despliegue   | Publicar en oleadas: 10 %, 25 % y 100   |     |             |                                |
| 5            |                                         |     | Operaciones | 10 días Registro de despliegue |
| gradual      | % de usuarios                           |     |             |                                |
Medir fallos, reseñas y rendimiento;
| 6 Monitoreo |     |     | Analítica | 7 días Informe posterior |
| ----------- | --- | --- | --------- | ------------------------ |
decidir reversión
3. Criterios de salida y reglas de decisión
| Indicador                        |     | Umbral  |     | Responsable de medir |
| -------------------------------- | --- | ------- | --- | -------------------- |
| Pruebas funcionales superadas    |     | ‡ 95 %  |     | QA                   |
| Errores críticos abiertos        |     | 0       |     | QA                   |
| Tasa de fallos en oleada de 10 % |     | < 1,0 % |     | Operaciones          |
Reversión (rollback) automática Si los fallos superan 2,0 % en 24 h Operaciones
4. Riesgos y controles
| Riesgo |     | Probabilidad | Control definido |     |
| ------ | --- | ------------ | ---------------- | --- |
Entrega con errores críticos sin detectar Media Lista de verificación obligatoria y revisión cruzada de QA
Retrasos por dependencias de las tiendas Alta Enviar a revisión con 5 días de margen
Sobrecarga de servidores en el lanzamiento Media Despliegue gradual y pruebas de carga previas
5. Integrantes participantes
| Nombre | Cargo / rol |     | Área | Asistencia |
| ------ | ----------- | --- | ---- | ---------- |
Gabriela Nieto Castaño Gerente de Producto (dueña del proceso) Producto Presente
Mateo Salazar Giraldo Gerente de Ingeniería Ingeniería Presente
| Andrés Felipe Mora | Director de QA |     | Calidad | Presente |
| ------------------ | -------------- | --- | ------- | -------- |
Héctor Fabián Ospina Director de Operaciones Operaciones Presente
Karen Patiño Yepes Analista de Datos Analítica Ausente (justificada)
Documento simulado con fines ilustrativos. Todo el contenido (personas, fechas, cifras) es ficticio. Página 1

ACTA DE FORMALIZACIÓN DE PROCESO
Acta N.º 006-2026
Proceso: Gestión de actualizaciones de aplicaciones móviles
6. Acuerdos y compromisos
Compromiso Responsable Fecha límite
Publicar el proceso en la intranet y capacitar a los equipos Gabriela Nieto 20 de noviembre de 2026
Configurar la reversión automática en el sistema de
Héctor Ospina 27 de noviembre de 2026
despliegue
Crear la plantilla de lista de verificación de QA Andrés Mora 25 de noviembre de 2026
Primera auditoría del proceso con una versión real Mateo Salazar 15 de enero de 2027
7. Comentarios y observaciones
Autor Comentario
Andrés Mora (QA) Propone que las pruebas de seguridad empiecen durante el desarrollo y no solo al final.
Héctor Ospina
Pide fijar ventanas de lanzamiento de martes a jueves para evitar fines de semana.
(Operaciones)
Mateo Salazar (Ingeniería) Acepta el plazo de 15 días de desarrollo, sujeto a revisión tras la primera auditoría.
8. Firmas de conformidad
______________________________ ______________________________
Gabriela Nieto Castaño Mateo Salazar Giraldo
Dueña del proceso - Gerente de Producto Aprueba - Gerente de Ingeniería
Documento simulado con fines ilustrativos. Todo el contenido (personas, fechas, cifras) es ficticio. Página 2