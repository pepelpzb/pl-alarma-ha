# 🛡️ PL Alarma (Home Assistant)

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![GitHub Release](https://img.shields.io/github/v/release/pepelpzb/pl-alarma-ha)](https://github.com/pepelpzb/pl-alarma-ha/releases)


Integración personalizada para **Home Assistant** que convierte tus sensores existentes en un sistema de alarma profesional gestionado por **habitaciones (áreas)**, con soporte para altavoces, voz TTS, cámaras, notificaciones críticas accionables, código de coacción y automatización de presencia.

---

## 📋 Características Principales

### 1. Control Granular por Habitaciones y Sensores Permitidos
* **Modos de armado independientes:** Configura qué habitaciones (`areas`) están vigiladas en cada modo:
  * **En Casa (`armed_home`)**
  * **Fuera de Casa (`armed_away`)**
  * **Noche (`armed_night`)**
* **Selección explícita de sensores (`allowed_sensors`):** Elige manualmente exactamente qué entidades `binary_sensor` forman parte de la alarma (puertas, ventanas, movimiento, vibración o detección de personas/vehículos de tus cámaras).
* **Zonas y modos instantáneos:** Define habitaciones de disparo inmediato (sin cuenta atrás de entrada) o modos enteros instantáneos (ej. modo *Noche*).
* **Verificación por doble sensor:** Opción para exigir que se activen dos sensores distintos dentro de una ventana de tiempo configurable antes de disparar la alarma, reduciendo falsas alarmas.
* **Bypass temporal:** Posibilidad de omitir sensores concretos de forma temporal hasta el próximo desarmado.
* **Excepción de **disparo instantáneo** por habitación o por modo: (por ejemplo, modo *Noche* sin retardo).
* **Comprobación previa al armado:** Bloquea el armado (o avisa) si queda alguna puerta o ventana abierta, y revisa el nivel de batería de todos los sensores vigilados.

### 2. Seguridad de Acceso y Tarjetas NFC
* **Código PIN y Código de Coacción (`duress_code`):** Si se introduce el código de coacción, la alarma aparenta desarmarse con normalidad pero envía en silencio una alerta crítica con capturas de cámara.
* **Bloqueo por fuerza bruta:** Bloquea temporalmente el teclado durante 5 minutos tras superar el máximo de intentos fallidos de PIN.
* **Control mediante Etiquetas NFC (`nfc_tags`):**
  * Selecciona directamente tus etiquetas registradas en Home Assistant.
  * **Alarma desarmada:** Arma automáticamente en el modo configurado (`En Casa`, `Fuera de Casa` o `Noche`).
  * **Alarma armada o disparada:** Desarma inmediatamente sin necesidad de introducir PIN.
  * **Seguridad anti-intrusión:** Si se escanea una tarjeta NFC **no autorizada** mientras la alarma está armada, registra el intento en el historial y envía una **notificación crítica** al móvil con botones para disparar la sirena o desarmar.

### 3. Automatización por Presencia (Salida y Llegada)
* **Detección de casa vacía por zona (`zone.home`):** Vigila el contador numérico de personas en casa. Cuando llega a `0` y la alarma sigue desarmada, puede:
  * Enviar una notificación recordatorio con botón directo para armar.
  * Armar automáticamente en modo *Fuera de Casa*.
* **Desarmado automático a la llegada (`arrival_trackers`):** Desarma la alarma en cuanto uno de los dispositivos o personas configurados entra en casa.

### 4. Audio, TTS y Restauración de Altavoces
* **Sirenas físicas y altavoces inteligentes:** Activa sirenas (`siren` / `switch`) y reproduce sonidos personalizados de aviso de entrada y sirena en tus `media_player`.
* **Carpeta interna para archivos `.mp3` de **aviso de entrada** y **sirena**, seleccionables desde un desplegable.
* **Avisos por voz (TTS):** Anuncia por los altavoces la habitación exacta donde se ha detectado la intrusión antes de activar la sirena.
  * Duración de sirena configurable (en segundos o sin fin).
* **Restauración automática:** Guarda el volumen, modo de repetición y estado de encendido/apagado previo de los altavoces antes de sonar y los restaura automáticamente al detenerse o desarmar.

### 5. Cámaras, Sabotaje, Baterías y Simulación
* **Capturas instantáneas:** Toma fotografías de las cámaras configuradas al dispararse la alarma (o usarse el código de coacción) y las adjunta directamente en las notificaciones móviles.
* **Simulación de presencia:** Enciende y apaga luces aleatoriamente durante la noche mientras la alarma está en modo *Fuera de Casa*.
* **Vigilancia de sabotaje (`tamper_alert`):** Alerta de forma crítica si un sensor pierde la conexión (`unavailable` / `unknown`) mientras la alarma está armada.
* **Control de baterías y zonas abiertas:** Comprueba al armar si hay puertas o ventanas abiertas (pudiendo bloquear el armado) y avisa si algún sensor de la alarma tiene batería baja.

---

## 🚀 Instalación

### Opción A: A través de HACS (Recomendado)
1. Abre **HACS** en tu Home Assistant.
2. Pulsa en los **tres puntos (⋮)** arriba a la derecha y selecciona **Repositorios personalizados**.
3. Añade la URL de este repositorio: `https://github.com/pepelpzb/pl-alarma-ha`
4. En categoría selecciona **Integración** y pulsa **Añadir**.
5. Busca **PL Alarma**, pulsa **Descargar** y reinicia Home Assistant.
6. **Reinicia Home Assistant** (*Ajustes > Sistema > Reiniciar*).

### Opción B: Instalación manual
1. Descarga la última versión desde la sección [Releases](https://github.com/pepelpzb/pl-alarma-ha).
2. Copia la carpeta `custom_components/pl-alarma` dentro de la carpeta `/config/custom_components/` de tu Home Assistant.
   ```text
   config/
   └── custom_components/
       └── pl_alarma/
           ├── __init__.py
           ├── alarm_control_panel.py
           ├── config_flow.py
           ├── manifest.json
           ├── strings.json
           ├── sounds/
           │   ├── aviso/
           │   └── sirena/
           └── translations/
               ├── en.json
               └── es.json
   ```
3. Reinicia Home Assistant.
4. **Reinicia Home Assistant** (*Ajustes > Sistema > Reiniciar*).

---

## 🎵 Añadir tus propios audios MP3

1. Conéctate a la carpeta de configuración de tu Home Assistant (`config/`).
2. Entra en `custom_components/pl_alarma/sounds/`:
   * Guarda los sonidos de cuenta atrás en `sounds/aviso/` (ej. `pitido.mp3`).
   * Guarda los sonidos de alarma en `sounds/sirena/` (ej. `sirena_fuerte.mp3`).
3. Al abrir las opciones de la integración, los archivos aparecerán automáticamente en los desplegables.

---

## ⚙️ Configuración inicial

1. Ve a **Ajustes > Dispositivos y servicios > Añadir integración**.
2. Busca **Mi Alarma Personalizada**.
3. Completa el asistente seleccionando habitaciones, altavoces, cámaras, dispositivos móviles a notificar y códigos PIN.
4. Para modificar cualquier ajuste más adelante, entra en **Ajustes > Dispositivos y servicios > Mi Alarma Personalizada > Configurar**.

---

## 📱 Requisitos para notificaciones críticas en el móvil

Para que las alertas de disparo y sabotaje suenen con el móvil en modo *No Molestar*:
* **Android:** Abre la app Home Assistant > *Ajustes > App complementaria > Notificaciones > Canales de notificación*, busca `alarm_stream` y activa **Ignorar No molestar**.
* **iOS:** Abre la app Home Assistant > *Ajustes > App complementaria > Notificaciones* y activa **Alertas críticas**.

---

## ⚙️ Requisitos previos recomendados en Home Assistant

* **Áreas asignadas:** Asegúrate de que todos tus sensores y cámaras tengan asignada su habitación correspondiente en **Ajustes > Dispositivos y servicios > Dispositivos / Entidades**, ya que la integración cruza tu lista de `allowed_sensors` con las habitaciones activas de cada modo.
* **Personas y Zona Casa:** Para que el armado automático al salir funcione correctamente, vincula los rastreadores móviles (`device_tracker`) a cada usuario en **Ajustes > Personas**, de modo que `zone.home` refleje con exactitud cuántas personas hay en casa.
* **Etiquetas NFC:** Da de alta tus tarjetas o llaveros en **Ajustes > Etiquetas** antes de seleccionarlos en la configuración de la alarma.

---

## 🛠️ Servicios disponibles

La integración registra dos servicios para usar en botones o automatizaciones:

* `pl_alarma.bypass_sensors`: Ignora temporalmente los `binary_sensor` indicados hasta que la alarma vuelva a desarmarse.
* `pl_alarma.clear_bypass`: Reactiva todos los sensores que estaban en bypass temporal.

---

## 🖥️ Tarjeta recomendada para el Panel (Lovelace)

Añade una tarjeta **Manual** en tu panel con el siguiente código YAML para controlar la alarma y visualizar zonas abiertas, baterías bajas e historial de eventos:

```yaml
type: vertical-stack
cards:
  - type: alarm-panel
    entity: alarm_control_panel.pl_alarma_personalizada_panel_principal
    name: Seguridad Casa
    states:
      - arm_home
      - arm_away
      - arm_night
  - type: markdown
    title: Estado e Historial
    content: >
      {% set e = 'alarm_control_panel.pl_alarma_personalizada_panel_principal' %}
      {% set abiertos = state_attr(e, 'open_sensors') %}
      {% set baterias = state_attr(e, 'low_batteries') %}
      {% set historial = state_attr(e, 'history') %}
      {% if state_attr(e, 'locked_out') %}
      🔐 **TECLADO BLOQUEADO TEMPORALMENTE**
      {% endif %}
      {% if abiertos %}
      ⚠️ **Sensores abiertos:** {{ abiertos | join(', ') }}
      {% else %}
      ✅ Todas las zonas cerradas.
      {% endif %}
      {% if baterias %}
      🔋 **Batería baja:** {{ baterias | join(', ') }}
      {% endif %}
      {% if historial %}
      ---
      **Últimos eventos:**
      {% for item in historial[:5] %}
      * {{ item }}
      {% endfor %}
      {% endif %}
```
Puedes añadir esta tarjeta en tu vista de Lovelace para visualizar en tiempo real los sensores vigilados, sensores abiertos, bypass activos e historial reciente:

```yaml
type: markdown
title: Estado PL Alarma
content: >
  **Estado:** {{ states('alarm_control_panel.pl_alarma_panel_principal') }}

  {% set abiertos = state_attr('alarm_control_panel.pl_alarma_panel_principal', 'open_sensors') or [] %}
  {% if abiertos | count > 0 %}
  **⚠️ Zonas abiertas al armar:**
  {% for s in abiertos %}
  - {{ s }}
  {% endfor %}
  {% endif %}

  **Sensores vigilados actualmente:** {{ (state_attr('alarm_control_panel.pl_alarma_panel_principal', 'active_sensors') or []) | count }}

  **Últimos eventos:**
  {% for evento in (state_attr('alarm_control_panel.pl_alarma_panel_principal', 'history') or [])[:5] %}
  - {{ evento }}
  {% endfor %}
```

Simulacro: Puedes añadir dos botones en tu vista de Lovelace para probar cada modo con un toque:

```yaml
type: horizontal-stack
cards:
  - type: button
    name: Prueba Silenciosa
    icon: mdi:bell-check-outline
    tap_action:
      action: call-service
      service: pl_alarma.test_alarm
      data:
        silent: true
        auto_stop_seconds: 10
  - type: button
    name: Prueba con Sirena (5s)
    icon: mdi:alarm-light-outline
    tap_action:
      action: call-service
      service: pl_alarma.test_alarm
      data:
        silent: false
        auto_stop_seconds: 5

```

---

## 📄 Licencia

Este proyecto se distribuye bajo la licencia **MIT**. Consulta el archivo [LICENSE](LICENSE) para más detalles.
