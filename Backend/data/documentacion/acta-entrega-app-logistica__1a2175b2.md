ACTA DE ENTREGA PARCIAL DE
SOFTWARE (FASE II)

Sistema Móvil de Trazabilidad Logística y Última Milla

Código: ACT-MOV-2026-042
Fecha: 04 de noviembre de 2026
Ciudad: Medellín, Colombia

1. Datos de Identificación

Proyecto

App Móvil "RutaExpress" para Conductores y Despachadores

Hito / Sprint Evaluado

Hito 2: Geolocalización en Tiempo Real y Prueba de Entrega Digital (POD)

Empresa Desarrolladora

Kinetix Mobile Labs S.A.S. (NIT 900.812.349-1)

Empresa Contratante

Transportes Rápidos del Valle S.A. (NIT 890.903.118-4)

Tipo de Acta

Entrega Parcial con Observaciones Menores (Aprobación Condicionada)

2. Alcance de la Entrega

El presente documento formaliza la entrega de los módulos correspondientes a la Fase II del aplicativo móvil
multiplataforma (Android e iOS) y su tablero web de monitoreo operativo, desplegados en el ambiente de
preproducción (Staging) para validación en campo con flota piloto.

3. Inventario de Componentes Entregados

ID

Módulo / Componente

Detalle Técnico

MOD-01

App Conductor (Android APK /
iOS)

Compilación v1.4.2 con lectura de códigos
QR, captura de firma en pantalla y foto.

MOD-02

Servicio de Telemetría GPS

MOD-03

Torre de Control Web

Envío de coordenadas cada 10 segundos
mediante WebSockets y almacenamiento
offline.

Mapa interactivo en tiempo real con
alertas de desvío de ruta y tiempos
estimados.

Dictamen

ACEPTADO

ACEPTADO

CON OBS.

MOD-04

Notificaciones Push y SMS

Alertas automáticas al destinatario final
cuando el vehículo está a 15 minutos.

ACEPTADO

Página 1 de 2

4. Observaciones y Compromisos de Ajuste

Se aprueba el hito para efectos de facturación parcial (40% del valor del contrato), dejando constancia de dos
ajustes menores que el proveedor resolverá sin costo antes del inicio de la Fase III:

Ticket

Descripción de la Observación

Severidad

Fecha Límite

OBS-108

OBS-112

En la Torre de Control Web, el filtro por placa vehicular
requiere recargar la vista cuando hay más de 200 rutas
activas.

Ajustar la compresión de fotografías de evidencia en
dispositivos Android de gama baja para no superar los
450 KB por imagen.

Baja (UI)

13/11/2026

Media

16/11/2026

5. Conformidad y Firmas

En constancia de lo anterior, firman los representantes técnicos y administrativos designados por ambas
organizaciones.

ENTREGA - KINETIX MOBILE LABS

RECIBE - TRANSPORTES RÁPIDOS DEL
VALLE

Ing. Mateo Valencia Gómez
Líder Técnico de Desarrollo Móvil
C.C. 1.037.612.890

Ing. Diana Carolina Ospina
Directora de Operaciones y Logística
C.C. 43.918.204

Página 2 de 2

