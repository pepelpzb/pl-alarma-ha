# 🛡️ PL Alarma para Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![GitHub Release](https://img.shields.io/github/v/release/pepelpzb/pl-alarma-ha)](https://github.com/pepelpzb/pl-alarma-ha/releases)


Integración personalizada para Home Assistant que transforma tus sensores actuales en un sistema de alarma por habitaciones con control visual, avisos sonoros y de voz, soporte para cámaras, tarjetas NFC y automatización de presencia.

---

## 📋 Funcionalidades Principales

### 1. Control por Habitaciones y Lista de Sensores
* **Cuatro modos de armado:** Define qué áreas vigilar en **En Casa** (`armed_home`), **Fuera de Casa** (`armed_away`), **Noche** (`armed_night`) y **Vacaciones** (`armed_vacation`).
* **Selección manual de sensores (`allowed_sensors`):** Escoge exactamente qué `binary_sensor` forman parte del sistema (puertas, ventanas, movimiento o detección de personas y vehículos de cámaras), cruzándolos automáticamente con el área asignada a cada sensor o cámara.
* **Disparo inmediato:** Configura habitaciones o modos completos que activan la sirena sin retardo de entrada.
* **Confirmación por doble sensor:** Exige la activación de dos sensores distintos dentro de una ventana de segundos antes de disparar, evitando falsas alarmas.
* **Verificación previa y bypass:** Comprueba puertas o ventanas abiertas (pudiendo impedir el armado) y niveles de batería al activar; permite ignorar sensores temporalmente hasta el siguiente desarmado.

### 2. Acceso por PIN y Etiquetas NFC
* **PIN y código de coacción (`duress_code`):** Desarma aparentemente el panel mientras envía en segundo plano una alerta crítica con capturas de cámara.
* **Protección anti-bloqueo:** Bloquea el teclado 5 minutos tras superar el límite de intentos fallidos.
* **Gestión con tarjetas NFC (`nfc_tags`):**
  * Elige tus etiquetas registradas directamente por su nombre en el asistente.
  * Escanear una tarjeta autorizada con la alarma desarmada la activa en el modo elegido; si ya está armada o sonando, la desarma al instante.
  * **Aviso de tarjeta no permitida:** Si se escanea una tarjeta no autorizada mientras la alarma está activa, registra el evento con su nombre o ID y envía una notificación crítica con botones para disparar o desarmar.

### 3. Automatización por Presencia
* **Salida mediante zona (`zone.home`):** Vigila el contador de personas en casa; al llegar a `0` con la alarma desarmada, envía un aviso accionable o arma automáticamente en *Fuera de Casa*.
* **Desarmado al llegar (`arrival_trackers`):** Desactiva la alarma cuando cualquiera de los rastreadores o personas configuradas entra en casa.

### 4. Audio, Voz TTS y Restauración de Altavoces
* **Avisos de entrada y salida:** Reproduce en bucle el audio seleccionado (`sounds/aviso/`) tanto en la cuenta atrás de llegada como en el retardo de salida.
* **TTS y sirenas:** Anuncia por voz la habitación afectada antes de activar sirenas físicas o el audio de sirena (`sounds/sirena/`).
* **Restauración inteligente:** Memoriza el volumen, modo de repetición y estado previo de cada `media_player` antes de emitir sonidos y los devuelve a su estado original al detenerse.

### 5. Cámaras, Sabotaje y Simulación Nocturna
* **Capturas ante intrusión:** Guarda instantáneas de las cámaras seleccionadas al dispararse (o usarse el código de coacción) y las adjunta en las alertas móviles, limpiando archivos antiguos automáticamente.
* **Simulación de presencia en Vacaciones:** Enciende y apaga luces aleatoriamente desde el anochecer hasta la hora límite configurada (`simulation_end_time`, por defecto `00:00:00`) únicamente cuando la alarma está en modo **Vacaciones**.
* **Alerta de desconexión (`tamper_alert`):** Notifica de forma crítica si un sensor vigilado pasa a `unavailable` o `unknown` estando armada.

---

## 🚀 Instalación

### Opción A: Mediante HACS
1. Abre **HACS** en Home Assistant, entra en el menú superior derecho (**⋮**) y pulsa **Repositorios personalizados**.
2. Pega la dirección del repositorio [pepelpzb/pl-alarma-ha](https://github.com/pepelpzb/pl-alarma-ha "Repositorio GitHub pl-alarma-ha"), elige la categoría **Integración** y pulsa **Añadir**.
3. Instala **PL Alarma** y reinicia Home Assistant.

### Opción B: Copia manual
1. Descarga el proyecto desde [GitHub Releases](https://github.com "Releases pl-alarma-ha").
2. Copia la carpeta `custom_components/pl_alarma` dentro de `/config/custom_components/` y reinicia Home Assistant.

---

## 🎵 Audios y Configuración Inicial

1. *(Opcional)* Coloca tus ficheros `.mp3`, `.wav` o `.ogg` dentro de `custom_components/pl_alarma/sounds/aviso/` y `sounds/sirena/` para seleccionarlos desde el menú.
2. Ve a **Ajustes > Dispositivos y servicios > Añadir integración**, busca **PL Alarma** y completa los pasos.
3. Asegúrate de que cámaras y sensores tengan asignada su habitación en Home Assistant, que los usuarios tengan sus rastreadores vinculados en **Ajustes > Personas**, y que tus etiquetas NFC estén creadas en **Ajustes > Etiquetas**.
4. Para que las alertas críticas suenen en modo *No molestar*, activa **Ignorar No molestar** en el canal `alarm_stream` (Android) o **Alertas críticas** en los permisos de la app (iOS).

---

## 🛠️ Servicios Disponibles

* `pl_alarma.bypass_sensors`: Omite temporalmente los sensores indicados hasta el próximo desarmado.
* `pl_alarma.clear_bypass`: Restaura todos los sensores omitidos.
* `pl_alarma.test_alarm`: Lanza un simulacro controlado (silencioso o con sirena) con auto-detención configurable para verificar cámaras, notificaciones y TTS.

---

## 🖥️ Tarjetas para el Panel (Lovelace)

### Panel principal, sensores vigilados e historial
```yaml
type: vertical-stack
cards:
  - type: alarm-panel
    entity: alarm_control_panel.pl_alarma_panel_principal
    name: Seguridad Casa
    states:
      - arm_home
      - arm_away
      - arm_night
      - arm_vacation
  - type: markdown
    title: Estado e Historial
    content: >
      {% set e = 'alarm_control_panel.pl_alarma_panel_principal' %}
      {% set abiertos = state_attr(e, 'open_sensors') or [] %}
      {% set baterias = state_attr(e, 'low_batteries') or [] %}
      {% set historial = state_attr(e, 'history') or [] %}
      {% if state_attr(e, 'locked_out') %}
      🔐 **TECLADO BLOQUEADO TEMPORALMENTE**
      {% endif %}
      **Sensores vigilados:** {{ (state_attr(e, 'active_sensors') or []) | count }}
      {% if abiertos | count > 0 %}
      ⚠️ **Zonas abiertas:** {{ abiertos | join(', ') }}
      {% else %}
      ✅ Todas las zonas cerradas.
      {% endif %}
      {% if baterias | count > 0 %}
      🔋 **Batería baja:** {{ baterias | join(', ') }}
      {% endif %}
      {% if historial | count > 0 %}
      ---
      **Últimos eventos:**
      {% for item in historial[:5] %}
      * {{ item }}
      {% endfor %}
      {% endif %}
```

### Botones de simulacro rápido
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

Distribuido bajo licencia **MIT** (consulta `LICENSE` en el repositorio).