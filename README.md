# 🛡️ PL Alarma (Home Assistant)

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![GitHub Release](https://img.shields.io/github/v/release/pepelpzb/pl-alarma-ha)](https://github.com/pepelpzb/pl-alarma-ha/releases)


Integración personalizada para **Home Assistant** que convierte tus sensores existentes en un sistema de alarma profesional gestionado por **habitaciones (áreas)**, con soporte para altavoces, voz TTS, cámaras, notificaciones críticas accionables, código de coacción y automatización de presencia.

---

## 📋 Características

* **Gestión por habitaciones (Áreas):** Selecciona directamente las habitaciones vigiladas en cada modo (`En Casa`, `Fuera de Casa`, `Noche`). Cualquier sensor nuevo añadido a esas habitaciones se integra automáticamente.
* **Protección contra falsas alarmas:**
  * Opción de exigir **2 sensores distintos** dentro de una ventana de tiempo antes de disparar.
  * Excepción de **disparo instantáneo** por habitación o por modo (por ejemplo, modo *Noche* sin retardo).
  * Servicio de **bypass temporal** para ignorar sensores concretos durante un armado.
* **Comprobación previa al armado:** Bloquea el armado (o avisa) si queda alguna puerta o ventana abierta, y revisa el nivel de batería de todos los sensores vigilados.
* **Audio integrado y TTS:**
  * Carpeta interna para archivos `.mp3` de **aviso de entrada** y **sirena**, seleccionables desde un desplegable.
  * Anuncio por voz (**TTS**) indicando la habitación exacta donde se produjo la intrusión antes de activar la sirena.
  * Duración de sirena configurable (en segundos o sin fin).
* **Cámaras y notificaciones críticas:**
  * Toma capturas (`snapshot`) de tus cámaras al dispararse la alarma, las adjunta en la notificación móvil y borra las antiguas automáticamente tras los días configurados.
  * Envío de **notificaciones críticas** (Android e iOS) que suenan incluso con el teléfono en silencio, con botones directos para **Desarmar** o **Disparar Sirena**.
* **Seguridad y anti-sabotaje:**
  * **PIN de coacción (Duress PIN):** Desarma aparentemente la alarma mientras envía en silencio una alerta crítica con fotos.
  * **Bloqueo por fuerza bruta:** Bloquea el teclado 5 minutos tras superar el máximo de intentos fallidos.
  * **Detección de sabotaje:** Alerta crítica inmediata si un sensor pierde conexión (`unavailable`) mientras la alarma está armada.
* **Presencia y simulación:**
  * Acción configurable cuando todos salen de casa (recordatorio push, armado automático o nada).
  * Desarmado automático al llegar a casa los trackers seleccionados.
  * Simulación aleatoria de presencia encendiendo y apagando luces de noche cuando está armada en modo *Fuera de Casa*.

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

---

## 📄 Licencia

Este proyecto se distribuye bajo la licencia **MIT**. Consulta el archivo [LICENSE](LICENSE) para más detalles.
