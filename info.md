# PL Alarma para Home Assistant

Sistema de alarma integral basado en tus propios sensores, organizado por **habitaciones (áreas)** y configurable al 100 % desde la interfaz gráfica.

### Características principales
* **Cuatro modos y selección explícita de sensores**: Configura habitaciones vigiladas para *En Casa*, *Fuera de Casa*, *Noche* y *Vacaciones*, eligiendo exactamente qué sensores (puertas, ventanas, movimiento o detección de cámaras) controla el sistema.
* **Disparo instantáneo y doble confirmación**: Evita falsas alarmas exigiendo 2 sensores distintos o dispara al instante en zonas críticas, además de permitir *bypass* temporal y simulacros de prueba (`pl_alarma.test_alarm`).
* **Control con tarjetas NFC**: Arma o desarma con etiquetas NFC registradas y recibe alertas críticas inmediatas si se escanea una tarjeta no autorizada con la alarma activada.
* **Altavoces, TTS y restauración automática**: Reproduce avisos de salida y entrada, anuncia por voz la habitación disparada y restaura el volumen y estado previo de los reproductores al detenerse.
* **Cámaras y notificaciones críticas**: Captura automática de fotos con limpieza periódica y notificaciones push que saltan el modo No Molestar con botones de acción.
* **Seguridad avanzada**: Código PIN de coacción (Duress PIN), bloqueo temporal tras intentos fallidos, alerta por sabotaje (`unavailable`) y revisión de baterías bajas.
* **Automatización de presencia**: Armado o recordatorio al llegar a `0` el contador de personas en casa (`zone.home`), desarmado automático al llegar y simulación de presencia nocturna con hora límite en modo *Vacaciones*.
