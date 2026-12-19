import asyncio
from datetime import datetime, timedelta
import os
import random

from homeassistant.components.alarm_control_panel import (
    AlarmControlPanelEntity,
    AlarmControlPanelEntityFeature,
    AlarmControlPanelState,
    CodeFormat,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_HOME,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
)
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

DOMAIN = "pl_alarma"
OPENING_DEVICE_CLASSES = {"door", "window", "opening", "garage_door"}

ACTION_DISARM = "PL_ALARMA_DISARM"
ACTION_TRIGGER = "PL_ALARMA_TRIGGER"
ACTION_ARM_AWAY = "PL_ALARMA_ARM_AWAY"

MODE_LABELS = {
    AlarmControlPanelState.ARMED_AWAY: "Fuera de Casa",
    AlarmControlPanelState.ARMED_HOME: "En Casa",
    AlarmControlPanelState.ARMED_NIGHT: "Noche",
    AlarmControlPanelState.ARMED_VACATION: "Vacaciones",
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    entity = MiAlarmaEntity(hass, entry)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = entity
    async_add_entities([entity])


class MiAlarmaEntity(AlarmControlPanelEntity, RestoreEntity):
    _attr_has_entity_name = True
    _attr_name = "Panel Principal"
    _attr_supported_features = (
        AlarmControlPanelEntityFeature.ARM_AWAY
        | AlarmControlPanelEntityFeature.ARM_HOME
        | AlarmControlPanelEntityFeature.ARM_NIGHT
        | AlarmControlPanelEntityFeature.ARM_VACATION
        | AlarmControlPanelEntityFeature.TRIGGER
    )
    _attr_code_format = CodeFormat.NUMBER

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_panel"
        self._attr_alarm_state = AlarmControlPanelState.DISARMED

        config = {**entry.data, **entry.options}
        self._areas_home: list[str] = config.get("areas_home", [])
        self._areas_away: list[str] = config.get("areas_away", [])
        self._areas_night: list[str] = config.get("areas_night", [])
        self._areas_vacation: list[str] = config.get("areas_vacation", [])
        self._simulation_end_time: str = config.get("simulation_end_time", "00:00:00")
        self._instant_areas: list[str] = config.get("instant_areas", [])
        self._instant_modes: list[str] = config.get("instant_modes", ["armed_night"])
        self._require_two: bool = config.get("require_two_sensors", False)
        self._confirm_window: int = int(config.get("confirmation_window", 60))
        self._tamper_alert: bool = config.get("tamper_alert", True)
        self._battery_threshold: int = int(config.get("battery_threshold", 15))
        self._allowed_sensors: set[str] = set(config.get("allowed_sensors", []))
        self._sirens: list[str] = config.get("sirens", [])
        self._speakers: list[str] = config.get("speakers", [])
        self._speaker_volume: float = float(config.get("speaker_volume", 0.8))
        self._pending_sound: str = config.get("pending_sound_url", "")
        self._siren_sound: str = config.get("siren_sound_url", "")
        self._tts_entity: str = config.get("tts_entity", "")
        self._siren_duration: int = int(config.get("siren_duration", 180))
        self._cameras: list[str] = config.get("cameras", [])
        self._simulation_lights: list[str] = config.get("simulation_lights", [])
        self._home_zone: str = config.get("home_zone", "zone.home")
        self._away_action: str = config.get("away_action", "notify")
        self._arrival_trackers: list[str] = config.get("arrival_trackers", [])
        self._notify_targets: list[str] = config.get("notify_targets", [])
        self._notify_arm_disarm: bool = config.get("notify_arm_disarm", True)
        self._block_arm_on_open: bool = config.get("block_arm_on_open", True)
        self._code: str = config.get("code", "")
        self._duress_code: str = config.get("duress_code", "")
        self._max_pin_attempts: int = int(config.get("max_pin_attempts", 3))
        self._exit_delay: int = int(config.get("exit_delay", 30))
        self._entry_delay: int = int(config.get("entry_delay", 20))

        raw_tags = config.get("nfc_tags", [])
        if isinstance(raw_tags, str):
            self._nfc_tags: set[str] = {
                t.strip() for t in raw_tags.split(",") if t.strip()
            }
        else:
            self._nfc_tags: set[str] = set(raw_tags)
        self._nfc_arm_mode: str = config.get("nfc_arm_mode", "armed_away")

        self._unsub_listeners = None
        self._unsub_persons = None
        self._unsub_arrivals = None
        self._unsub_actions = None
        self._timer_task: asyncio.Task | None = None
        self._sim_task: asyncio.Task | None = None
        self._speaker_loop_task: asyncio.Task | None = None

        self._triggered_by: str | None = None
        self._triggered_area: str | None = None
        self._open_sensors_on_arm: list[str] = []
        self._low_batteries: list[str] = []
        self._bypassed_sensors: set[str] = set()
        self._first_trigger: tuple[str, datetime] | None = None
        self._previous_armed_state: AlarmControlPanelState = (
            AlarmControlPanelState.ARMED_AWAY
        )

        self._failed_attempts: int = 0
        self._lockout_until: datetime | None = None
        self._history: list[str] = []

        self._saved_speaker_states: dict[str, dict] = {}

    def _log_event(self, text: str) -> None:
        stamp = datetime.now().strftime("%d/%m %H:%M")
        self._history.insert(0, f"{stamp} - {text}")
        self._history = self._history[:15]

    def add_bypass(self, entity_ids: list[str]) -> None:
        self._bypassed_sensors.update(entity_ids)
        self._log_event(f"Bypass activado: {', '.join(entity_ids)}")
        self.async_write_ha_state()

    def clear_bypass(self) -> None:
        self._bypassed_sensors.clear()
        self.async_write_ha_state()

    def _get_sensors_for_areas(
        self, target_areas: list[str]
    ) -> dict[str, tuple[str, str]]:
        """Devuelve {entity_id: (area_id, area_name)} de los sensores permitidos en esas áreas."""
        if not target_areas or not self._allowed_sensors:
            return {}

        ent_reg = er.async_get(self.hass)
        dev_reg = dr.async_get(self.hass)
        area_reg = ar.async_get(self.hass)
        active_sensors: dict[str, tuple[str, str]] = {}

        for entity_id in self._allowed_sensors:
            if entity_id in self._bypassed_sensors:
                continue

            entry = ent_reg.async_get(entity_id)
            if not entry:
                continue

            area_id = entry.area_id
            if not area_id and entry.device_id:
                device = dev_reg.async_get(entry.device_id)
                if device:
                    area_id = device.area_id

            if area_id and area_id in target_areas:
                area = area_reg.async_get_area(area_id)
                area_name = area.name if area else area_id
                active_sensors[entity_id] = (area_id, area_name)

        return active_sensors

    def _get_active_sensors(
        self, mode: AlarmControlPanelState | None = None
    ) -> dict[str, tuple[str, str]]:
        target = mode or self._attr_alarm_state
        if target == AlarmControlPanelState.ARMED_HOME:
            return self._get_sensors_for_areas(self._areas_home)
        if target == AlarmControlPanelState.ARMED_NIGHT:
            return self._get_sensors_for_areas(self._areas_night)
        if target == AlarmControlPanelState.ARMED_VACATION:
            return self._get_sensors_for_areas(self._areas_vacation)
        if target in (
            AlarmControlPanelState.ARMED_AWAY,
            AlarmControlPanelState.ARMING,
        ):
            return self._get_sensors_for_areas(self._areas_away)
        return {}

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "triggered_by": self._triggered_by,
            "triggered_area": self._triggered_area,
            "open_sensors": self._open_sensors_on_arm,
            "low_batteries": self._low_batteries,
            "bypassed_sensors": list(self._bypassed_sensors),
            "active_sensors": list(self._get_active_sensors().keys()),
            "locked_out": self._is_locked_out(),
            "history": self._history,
        }

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state:
            if "history" in last_state.attributes:
                self._history = list(last_state.attributes["history"])[:15]
            if last_state.state:
                valid_states = {s.value: s for s in AlarmControlPanelState}
                if last_state.state in valid_states:
                    restored = valid_states[last_state.state]
                    if restored == AlarmControlPanelState.ARMING:
                        self._attr_alarm_state = AlarmControlPanelState.ARMED_AWAY
                    elif restored == AlarmControlPanelState.PENDING:
                        await self._trigger_alarm()
                    else:
                        self._attr_alarm_state = restored
                        if restored in (
                            AlarmControlPanelState.ARMED_AWAY,
                            AlarmControlPanelState.ARMED_HOME,
                            AlarmControlPanelState.ARMED_NIGHT,
                            AlarmControlPanelState.ARMED_VACATION,
                        ):
                            self._previous_armed_state = restored

        if self._attr_alarm_state == AlarmControlPanelState.ARMED_VACATION:
            self._start_simulation()

        all_areas = list(set(self._areas_home + self._areas_away + self._areas_night + self._areas_vacation))
        all_sensors = list(self._get_sensors_for_areas(all_areas).keys())
        if all_sensors:
            self._unsub_listeners = async_track_state_change_event(
                self.hass, all_sensors, self._on_sensor_change
            )

        if self._home_zone and self._away_action != "none":
            self._unsub_persons = async_track_state_change_event(
                self.hass, [self._home_zone], self._on_person_leave
            )

        if self._arrival_trackers:
            self._unsub_arrivals = async_track_state_change_event(
                self.hass, self._arrival_trackers, self._on_tracker_arrive
            )

        if self._nfc_tags:
            self._unsub_tags = self.hass.bus.async_listen(
                "tag_scanned", self._on_tag_scanned
            )

        self._unsub_actions = self.hass.bus.async_listen(
            "mobile_app_notification_action", self._on_notification_action
        )

    async def async_will_remove_from_hass(self) -> None:
        self.hass.data.get(DOMAIN, {}).pop(self._entry.entry_id, None)
        if self._unsub_listeners:
            self._unsub_listeners()
        if self._unsub_persons:
            self._unsub_persons()
        if self._unsub_arrivals:
            self._unsub_arrivals()
        if self._unsub_actions:
            self._unsub_actions()
        if self._unsub_tags:
            self._unsub_tags()
        self._cancel_timer()
        await self._stop_simulation()

    def _cancel_timer(self) -> None:
        if self._timer_task and not self._timer_task.done():
            self._timer_task.cancel()

    # --- SEGURIDAD DE CÓDIGO, COACCIÓN Y BLOQUEO ---
    def _is_locked_out(self) -> bool:
        if not self._lockout_until:
            return False
        if dt_util.utcnow() >= self._lockout_until:
            self._lockout_until = None
            self._failed_attempts = 0
            return False
        return True

    def _verify_pin(self, code: str | None, allow_duress: bool = False) -> str:
        """Devuelve 'ok', 'duress', o lanza HomeAssistantError si falla o está bloqueado."""
        if self._is_locked_out():
            remaining = int((self._lockout_until - dt_util.utcnow()).total_seconds())
            raise HomeAssistantError(
                f"Teclado bloqueado por intentos fallidos. Espera {max(1, remaining)}s."
            )
        if not self._code:
            return "ok"
        if allow_duress and self._duress_code and code == self._duress_code:
            self._failed_attempts = 0
            return "duress"
        if code == self._code:
            self._failed_attempts = 0
            return "ok"
        self._failed_attempts += 1
        self._log_event(f"Intento de PIN fallido ({self._failed_attempts})")
        if (
            self._max_pin_attempts > 0
            and self._failed_attempts >= self._max_pin_attempts
        ):
            self._lockout_until = dt_util.utcnow() + timedelta(minutes=5)
            self._log_event("Teclado bloqueado 5 min por exceso de intentos")
            self.hass.async_create_task(
                self._send_notification(
                    "🔐 Bloqueo de seguridad en alarma",
                    f"Se han superado los {self._max_pin_attempts} intentos fallidos de PIN. Bloqueado 5 minutos.",
                    critical=True,
                )
            )
            self.async_write_ha_state()
            raise HomeAssistantError(
                "Demasiados intentos fallidos. Teclado bloqueado 5 minutos."
            )
        self.async_write_ha_state()
        raise HomeAssistantError("Código PIN incorrecto.")

    # --- SIMULACIÓN DE PRESENCIA ---
    def _start_simulation(self) -> None:
        if not self._simulation_lights:
            return
        if self._sim_task and not self._sim_task.done():
            return
        self._sim_task = self.hass.async_create_task(self._presence_simulation_loop())

    async def _stop_simulation(self) -> None:
        if self._sim_task and not self._sim_task.done():
            self._sim_task.cancel()
        if self._simulation_lights:
            for light_id in self._simulation_lights:
                domain = light_id.split(".")[0]
                await self.hass.services.async_call(
                    domain, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: light_id}, blocking=False
                )

    def _is_within_simulation_hours(self) -> bool:
        sun = self.hass.states.get("sun.sun")
        if not sun or sun.state != "below_horizon":
            return False
        now = dt_util.now().time()
        try:
            parts = [int(p) for p in self._simulation_end_time.split(":")]
            end_t = datetime.min.time().replace(
                hour=parts[0],
                minute=parts[1] if len(parts) > 1 else 0,
                second=parts[2] if len(parts) > 2 else 0,
            )
        except (ValueError, IndexError):
            end_t = datetime.min.time().replace(hour=0, minute=0)

        # Si el límite es medianoche exacta (00:00), solo es válido antes de las 00:00 (tarde/noche)
        if end_t.hour == 0 and end_t.minute == 0 and end_t.second == 0:
            return now >= datetime.min.time().replace(hour=12)
        # Si el límite es de madrugada (ej. 01:30), es válido entre las 12:00 y esa hora
        if end_t.hour < 12:
            return now >= datetime.min.time().replace(hour=12) or now < end_t
        return now < end_t


    async def _presence_simulation_loop(self) -> None:
        while self._attr_alarm_state == AlarmControlPanelState.ARMED_VACATION:
            if self._is_within_simulation_hours() and self._simulation_lights:
                chosen = random.choice(self._simulation_lights)
                domain = chosen.split(".")[0]
                await self.hass.services.async_call(
                    domain, SERVICE_TURN_ON, {ATTR_ENTITY_ID: chosen}, blocking=False
                )
                await asyncio.sleep(random.randint(900, 2400))
                await self.hass.services.async_call(
                    domain, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: chosen}, blocking=False
                )
                await asyncio.sleep(random.randint(600, 1800))
            else:
                await asyncio.sleep(600)

    # --- NOTIFICACIONES CRÍTICAS Y ACCIONABLES ---
    async def _send_notification(
        self,
        title: str,
        message: str,
        image_urls: list[str] | None = None,
        critical: bool = False,
        actions: list[dict[str, str]] | None = None,
    ) -> None:
        for target in self._notify_targets:
            if "." not in target:
                continue
            domain, service = target.split(".", 1)
            data_payload: dict = {}
            if critical:
                data_payload["ttl"] = 0
                data_payload["priority"] = "high"
                data_payload["channel"] = "alarm_stream"
                data_payload["push"] = {
                    "sound": {"name": "default", "critical": 1, "volume": 1.0}
                }
            if actions:
                data_payload["actions"] = actions
            try:
                if not image_urls:
                    payload = {"title": title, "message": message}
                    if data_payload:
                        payload["data"] = data_payload
                    await self.hass.services.async_call(
                        domain, service, payload, blocking=False
                    )
                else:
                    for idx, img_url in enumerate(image_urls):
                        msg = message if idx == 0 else f"Captura adicional ({idx + 1})"
                        img_data = {**data_payload, "image": img_url}
                        await self.hass.services.async_call(
                            domain,
                            service,
                            {"title": title, "message": msg, "data": img_data},
                            blocking=False,
                        )
            except Exception:
                continue


    @callback
    def _on_notification_action(self, event: Event) -> None:
        action = event.data.get("action")
        if action == ACTION_DISARM:
            self.hass.async_create_task(
                self._execute_disarm(source="Notificación móvil", notify=True)
            )
        elif action == ACTION_TRIGGER:
            self.hass.async_create_task(self.async_alarm_trigger())
        elif (
            action == ACTION_ARM_AWAY
            and self._attr_alarm_state == AlarmControlPanelState.DISARMED
        ):
            self.hass.async_create_task(
                self._arm_with_mode(
                    AlarmControlPanelState.ARMED_AWAY,
                    use_exit_delay=True,
                    source="Notificación móvil",
                )
            )

    # --- ARMADO Y DESARMADO POR TARJETA NFC ---
    @callback
    def _on_tag_scanned(self, event: Event) -> None:
        tag_id = event.data.get("tag_id")
        if not tag_id:
            return

        # Buscar el nombre amigable de la etiqueta (esté o no autorizada)
        tag_name = tag_id
        tag_data = self.hass.data.get("tag")
        if tag_data and hasattr(tag_data, "async_items"):
            for item in tag_data.async_items():
                if item.get("id") == tag_id:
                    tag_name = item.get("name") or tag_id
                    break

        # Si la tarjeta NO está autorizada
        if tag_id not in self._nfc_tags:
            if self._attr_alarm_state != AlarmControlPanelState.DISARMED:
                label = f"{tag_name} ({tag_id})" if tag_name != tag_id else tag_id
                self._log_event(f"⚠️ Tarjeta NFC no autorizada: {label}")
                self.async_write_ha_state()
                self.hass.async_create_task(
                    self._send_notification(
                        "🚫 Tarjeta NFC no autorizada",
                        f"Se ha escaneado una tarjeta no permitida ({label}) con la alarma activada.",
                        critical=True,
                        actions=[
                            {"action": ACTION_TRIGGER, "title": "Disparar Sirena"},
                            {"action": ACTION_DISARM, "title": "Desarmar"},
                        ],
                    )
                )
            return

        if self._attr_alarm_state == AlarmControlPanelState.DISARMED:
            mode_map = {
                "armed_away": (AlarmControlPanelState.ARMED_AWAY, True),
                "armed_home": (AlarmControlPanelState.ARMED_HOME, False),
                "armed_night": (AlarmControlPanelState.ARMED_NIGHT, False),
                "armed_vacation": (AlarmControlPanelState.ARMED_VACATION, True),
            }
            target_mode, use_delay = mode_map.get(
                self._nfc_arm_mode, (AlarmControlPanelState.ARMED_AWAY, True)
            )
            self.hass.async_create_task(
                self._arm_with_mode(
                    target_mode,
                    use_exit_delay=use_delay,
                    source=f"Tarjeta NFC ({tag_name})",
                )
            )
        else:
            self.hass.async_create_task(
                self._execute_disarm(
                    source=f"Tarjeta NFC ({tag_name})", notify=True
                )
            )


        # Buscar el nombre amigable de la etiqueta autorizada
        tag_name = tag_id
        tag_data = self.hass.data.get("tag")
        if tag_data and hasattr(tag_data, "async_items"):
            for item in tag_data.async_items():
                if item.get("id") == tag_id:
                    tag_name = item.get("name") or tag_id
                    break

        if self._attr_alarm_state == AlarmControlPanelState.DISARMED:
            mode_map = {
                "armed_away": (AlarmControlPanelState.ARMED_AWAY, True),
                "armed_home": (AlarmControlPanelState.ARMED_HOME, False),
                "armed_night": (AlarmControlPanelState.ARMED_NIGHT, False),
                "armed_vacation": (AlarmControlPanelState.ARMED_VACATION, True),
            }
            target_mode, use_delay = mode_map.get(
                self._nfc_arm_mode, (AlarmControlPanelState.ARMED_AWAY, True)
            )
            self.hass.async_create_task(
                self._arm_with_mode(
                    target_mode,
                    use_exit_delay=use_delay,
                    source=f"Tarjeta NFC ({tag_name})",
                )
            )
        else:
            self.hass.async_create_task(
                self._execute_disarm(
                    source=f"Tarjeta NFC ({tag_name})", notify=True
                )
            )

    # --- SALIDA Y LLEGADA POR PRESENCIA ---
    @callback
    def _on_person_leave(self, event: Event) -> None:
        if self._away_action == "none":
            return
        if self._attr_alarm_state != AlarmControlPanelState.DISARMED:
            return
        old_state = event.data.get("old_state")
        new_state = event.data.get("new_state")
        if not new_state:
            return
        try:
            new_count = int(float(new_state.state))
            old_count = int(float(old_state.state)) if old_state else 1
        except (ValueError, TypeError):
            return

        if new_count != 0 or old_count == 0:
            return

        if self._away_action == "notify":
            self.hass.async_create_task(
                self._send_notification(
                    "🏠 Casa vacía sin alarma",
                    "El contador de personas en casa ha llegado a 0 y la alarma sigue desarmada.",
                    actions=[
                        {"action": ACTION_ARM_AWAY, "title": "Armar Fuera de Casa"}
                    ],
                )
            )
        elif self._away_action == "auto_arm":
            self.hass.async_create_task(self._auto_arm_on_leave())

    async def _auto_arm_on_leave(self) -> None:
        try:
            await self._arm_with_mode(
                AlarmControlPanelState.ARMED_AWAY,
                use_exit_delay=True,
                source="Salida automática",
            )
        except HomeAssistantError as err:
            await self._send_notification(
                "⚠️ No se pudo armar automáticamente",
                str(err),
            )

    @callback
    def _on_tracker_arrive(self, event: Event) -> None:
        if self._attr_alarm_state == AlarmControlPanelState.DISARMED:
            return
        old_state = event.data.get("old_state")
        new_state = event.data.get("new_state")
        if not new_state or new_state.state != STATE_HOME:
            return
        if old_state and old_state.state == STATE_HOME:
            return
        who = new_state.name or event.data.get("entity_id", "Dispositivo")
        self.hass.async_create_task(
            self._execute_disarm(source=f"Llegada de {who}", notify=True)
        )

    # --- REVISIÓN DE BATERÍAS (SOLO SENSORES DE LA ALARMA) ---
    def _check_batteries(self) -> list[str]:
        if not self._battery_threshold or not self._allowed_sensors:
            return []
        ent_reg = er.async_get(self.hass)
        alarm_devices = {
            entry.device_id
            for eid in self._allowed_sensors
            if (entry := ent_reg.async_get(eid)) and entry.device_id
        }
        if not alarm_devices:
            return []

        low_batteries = []
        for state in self.hass.states.async_all("sensor"):
            if state.attributes.get("device_class") != "battery":
                continue
            bat_entry = ent_reg.async_get(state.entity_id)
            if not bat_entry or bat_entry.device_id not in alarm_devices:
                continue
            try:
                level = float(state.state)
                if level <= self._battery_threshold:
                    name = state.attributes.get("friendly_name", state.entity_id)
                    low_batteries.append(f"{name} ({int(level)}%)")
            except (ValueError, TypeError):
                pass
        self._low_batteries = low_batteries
        return low_batteries

    def _save_speaker_states(self) -> None:
        if not self._speakers or self._saved_speaker_states:
            return
        for spk in self._speakers:
            st = self.hass.states.get(spk)
            if not st:
                continue
            self._saved_speaker_states[spk] = {
                "state": st.state,
                "volume": st.attributes.get("volume_level"),
                "repeat": st.attributes.get("repeat"),
            }

    async def _safe_stop_speakers(self) -> None:
        """Detiene solo los altavoces activos e ignora errores de Google Cast."""
        for spk in self._speakers:
            st = self.hass.states.get(spk)
            if st and st.state in ("playing", "paused", "buffering"):
                try:
                    await self.hass.services.async_call(
                        "media_player",
                        "media_stop",
                        {ATTR_ENTITY_ID: spk},
                        blocking=True,
                    )
                except Exception:
                    pass

    async def _restore_speaker_states(self) -> None:
        if not self._saved_speaker_states:
            return
        saved = dict(self._saved_speaker_states)
        self._saved_speaker_states.clear()

        for spk, info in saved.items():
            prev_volume = info.get("volume")
            prev_repeat = info.get("repeat")
            prev_state = info.get("state")

            try:
                state_obj = self.hass.states.get(spk)
                supported = (
                    state_obj.attributes.get("supported_features", 0)
                    if state_obj
                    else 0
                )
                if prev_repeat is not None and (supported & 262144):
                    await self.hass.services.async_call(
                        "media_player",
                        "repeat_set",
                        {ATTR_ENTITY_ID: spk, "repeat": prev_repeat},
                        blocking=False,
                    )
                if prev_volume is not None:
                    await self.hass.services.async_call(
                        "media_player",
                        "volume_set",
                        {ATTR_ENTITY_ID: spk, "volume_level": prev_volume},
                        blocking=False,
                    )
                if prev_state == "off":
                    await self.hass.services.async_call(
                        "media_player",
                        SERVICE_TURN_OFF,
                        {ATTR_ENTITY_ID: spk},
                        blocking=False,
                    )
            except Exception:
                continue

    def _read_local_audio_duration(self, media_url: str) -> float | None:
        clean_url = media_url.split("?")[0]
        if not clean_url.startswith(("/pl_alarma_sounds/aviso/", "/pl_alarma_sounds/sirena/")):
            return None

        rel_path = clean_url[len("/pl_alarma_sounds/") :].replace("/", os.sep)
        file_path = os.path.join(os.path.dirname(__file__), "sounds", rel_path)
        if not os.path.isfile(file_path):
            return None

        try:
            from mutagen import File as MutagenFile

            audio = MutagenFile(file_path)
            if audio and audio.info and getattr(audio.info, "length", 0) > 0:
                return float(audio.info.length)
        except Exception:
            pass
        return None


    def _stop_speaker_loop(self) -> None:
        if self._speaker_loop_task and not self._speaker_loop_task.done():
            self._speaker_loop_task.cancel()
        self._speaker_loop_task = None

    async def _media_repeat_worker(self, media_url: str, duration: float | None) -> None:
        try:
            while True:
                try:
                    await self.hass.services.async_call(
                        "media_player",
                        "play_media",
                        {
                            ATTR_ENTITY_ID: self._speakers,
                            "media_content_id": media_url,
                            "media_content_type": "music",
                        },
                        blocking=False,
                    )
                except Exception:
                    pass

                wait_seconds = duration
                if not wait_seconds:
                    await asyncio.sleep(1.0)
                    for spk in self._speakers:
                        st = self.hass.states.get(spk)
                        if st and st.attributes.get("media_duration"):
                            wait_seconds = max(
                                0.5, float(st.attributes["media_duration"]) - 0.8
                            )
                            break
                    if not wait_seconds:
                        wait_seconds = 3.0
                else:
                    wait_seconds = max(0.5, wait_seconds + 0.15)

                await asyncio.sleep(wait_seconds)
        except asyncio.CancelledError:
            pass

    async def _speak_tts(self, message: str) -> None:
        if not self._speakers or not self._tts_entity:
            return
        self._stop_speaker_loop()
        self._save_speaker_states()
        try:
            await self._safe_stop_speakers()
            await asyncio.sleep(0.3)
            await self.hass.services.async_call(
                "media_player",
                "volume_set",
                {ATTR_ENTITY_ID: self._speakers, "volume_level": self._speaker_volume},
                blocking=True,
            )
            for spk in self._speakers:
                await self.hass.services.async_call(
                    "tts",
                    "speak",
                    {
                        ATTR_ENTITY_ID: self._tts_entity,
                        "media_player_entity_id": spk,
                        "message": message,
                    },
                    blocking=True,
                )
            await asyncio.sleep(4.0)
        except Exception as err:
            import logging
            logging.getLogger(__name__).warning("Error TTS alarma: %s", err)

    async def _play_on_speakers(self, media_url: str | None) -> None:
        if not self._speakers:
            return
        self._stop_speaker_loop()
        if not media_url:
            await self._safe_stop_speakers()
            await self._restore_speaker_states()
            return

        self._save_speaker_states()
        try:
            await self.hass.services.async_call(
                "media_player",
                "volume_set",
                {ATTR_ENTITY_ID: self._speakers, "volume_level": self._speaker_volume},
                blocking=True,
            )
        except Exception:
            pass
        await asyncio.sleep(0.4)

        needs_manual_loop = False
        for spk in self._speakers:
            state_obj = self.hass.states.get(spk)
            supported = (
                state_obj.attributes.get("supported_features", 0) if state_obj else 0
            )
            if supported & 262144:
                try:
                    await self.hass.services.async_call(
                        "media_player",
                        "repeat_set",
                        {ATTR_ENTITY_ID: spk, "repeat": "all"},
                        blocking=False,
                    )
                except Exception:
                    needs_manual_loop = True
            else:
                needs_manual_loop = True

        if needs_manual_loop:
            duration = await self.hass.async_add_executor_job(
                self._read_local_audio_duration, media_url
            )
            self._speaker_loop_task = self.hass.async_create_task(
                self._media_repeat_worker(media_url, duration)
            )
        else:
            try:
                await self.hass.services.async_call(
                    "media_player",
                    "play_media",
                    {
                        ATTR_ENTITY_ID: self._speakers,
                        "media_content_id": media_url,
                        "media_content_type": "music",
                    },
                    blocking=False,
                )
            except Exception:
                pass


    async def _set_sirens(self, turn_on: bool) -> None:
        if self._sirens:
            service = SERVICE_TURN_ON if turn_on else SERVICE_TURN_OFF
            for entity_id in self._sirens:
                domain = entity_id.split(".")[0]
                try:
                    await self.hass.services.async_call(
                        domain, service, {ATTR_ENTITY_ID: entity_id}, blocking=False
                    )
                except Exception:
                    continue
        if turn_on:
            if self._tts_entity:
                zona = self._triggered_area or "zona protegida"
                await self._speak_tts(f"Atención. Alarma disparada en {zona}.")
            if self._siren_sound:
                await self._play_on_speakers(self._siren_sound)
            elif self._tts_entity:
                await self._restore_speaker_states()
        else:
            await self._play_on_speakers(None)


    async def _capture_cameras(self) -> list[str]:
        if not self._cameras:
            return []
        folder = self.hass.config.path("www", "alarma_capturas")
        await self.hass.async_add_executor_job(os.makedirs, folder, True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        local_urls: list[str] = []
        for cam_id in self._cameras:
            cam_slug = cam_id.split(".")[-1]
            filename = f"{timestamp}_{cam_slug}.jpg"
            filepath = os.path.join(folder, filename)
            try:
                await self.hass.services.async_call(
                    "camera",
                    "snapshot",
                    {ATTR_ENTITY_ID: cam_id, "filename": filepath},
                    blocking=True,
                )
                local_urls.append(f"/local/alarma_capturas/{filename}")
            except Exception:
                continue
        return local_urls

    # --- MÁQUINA DE ESTADOS DE ARMADO Y DISPARO ---
    def _check_open_sensors(self, target_mode: AlarmControlPanelState) -> list[str]:
        sensors = self._get_active_sensors(target_mode)
        open_list = []
        for entity_id, (_, area_name) in sensors.items():
            state = self.hass.states.get(entity_id)
            if not state or state.state != STATE_ON:
                continue
            # Solo bloquear/avisar al armar por puertas/ventanas abiertas (no por cámaras o movimiento)
            dev_class = state.attributes.get("device_class")
            if dev_class and dev_class not in OPENING_DEVICE_CLASSES:
                continue
            friendly = state.name or entity_id
            open_list.append(f"{friendly} ({area_name})")
        self._open_sensors_on_arm = open_list
        return open_list

    async def _arm_with_mode(
        self,
        target_mode: AlarmControlPanelState,
        use_exit_delay: bool,
        source: str = "Panel",
    ) -> None:
        open_sensors = self._check_open_sensors(target_mode)
        if open_sensors:
            lista = ", ".join(open_sensors)
            if self._block_arm_on_open:
                self.async_write_ha_state()
                raise HomeAssistantError(
                    f"No se puede armar la alarma. Sensores abiertos: {lista}"
                )
            await self._send_notification(
                "⚠️ Alarma armada con zonas abiertas", f"Quedan abiertos: {lista}"
            )
        low_bats = self._check_batteries()
        if low_bats:
            await self._send_notification(
                "🔋 Batería baja en sensores de alarma",
                f"Revisa las pilas de: {', '.join(low_bats)}",
            )
        self._cancel_timer()
        self._triggered_by = None
        self._triggered_area = None
        self._first_trigger = None
        self._previous_armed_state = target_mode
        mode_name = MODE_LABELS.get(target_mode, target_mode.value)
        self._log_event(f"Armada ({mode_name}) - {source}")
        if self._notify_arm_disarm:
            await self._send_notification(
                f"🛡️ Alarma armada ({mode_name})",
                f"Activada desde: {source}.",
            )
        if use_exit_delay and self._exit_delay > 0:
            self._attr_alarm_state = AlarmControlPanelState.ARMING
            self.async_write_ha_state()
            await self._play_on_speakers(self._pending_sound)
            self._timer_task = self.hass.async_create_task(
                self._delayed_arm(self._exit_delay, target_mode)
            )
        else:
            self._attr_alarm_state = target_mode
            self.async_write_ha_state()
            if target_mode == AlarmControlPanelState.ARMED_VACATION:
                self._start_simulation()

    async def _delayed_arm(
        self, seconds: int, target_state: AlarmControlPanelState
    ) -> None:
        await asyncio.sleep(seconds)
        await self._play_on_speakers(None)
        self._attr_alarm_state = target_state
        self.async_write_ha_state()
        if target_state == AlarmControlPanelState.ARMED_VACATION:
            self._start_simulation()

    async def _trigger_alarm(self) -> None:
        self._cancel_timer()
        self._attr_alarm_state = AlarmControlPanelState.TRIGGERED
        sensor_txt = self._triggered_by or "Manual"
        area_txt = self._triggered_area or "Desconocida"
        self._log_event(f"🚨 DISPARADA: {sensor_txt} ({area_txt})")
        self.async_write_ha_state()

        # 1. Activar sirenas, TTS y sonido INMEDIATAMENTE (corta el pitido de entrada)
        await self._set_sirens(True)
        if self._siren_duration > 0:
            self._timer_task = self.hass.async_create_task(
                self._siren_timeout(self._siren_duration)
            )

        # 2. Capturar cámaras y enviar notificaciones en segundo plano sin bloquear la sirena
        images = await self._capture_cameras()
        await self._send_notification(
            "🚨 ¡ALARMA DISPARADA!",
            f"Sensor: {sensor_txt} | Habitación: {area_txt}",
            image_urls=images,
            critical=True,
            actions=[{"action": ACTION_DISARM, "title": "Desarmar Alarma"}],
        )


    async def _siren_timeout(self, seconds: int) -> None:
        await asyncio.sleep(seconds)
        await self._set_sirens(False)
        self._first_trigger = None
        self._attr_alarm_state = self._previous_armed_state
        self._log_event("Sirena detenida por tiempo; alarma rearmada")
        self.async_write_ha_state()
        await self._send_notification(
            "🔕 Sirena detenida automáticamente",
            f"Tras {seconds}s, la alarma vuelve a estar vigilando.",
        )

    async def _entry_countdown(self, seconds: int) -> None:
        await asyncio.sleep(seconds)
        await self._trigger_alarm()

    async def _execute_disarm(
        self, source: str = "Panel", notify: bool = True
    ) -> None:
        was_triggered = self._attr_alarm_state == AlarmControlPanelState.TRIGGERED
        self._cancel_timer()
        await self._stop_simulation()
        self._triggered_by = None
        self._triggered_area = None
        self._first_trigger = None
        self._open_sensors_on_arm = []
        self._bypassed_sensors.clear()
        self._attr_alarm_state = AlarmControlPanelState.DISARMED
        await self._set_sirens(False)
        self._log_event(f"Desarmada - {source}")
        self.async_write_ha_state()
        if notify and (self._notify_arm_disarm or was_triggered):
            await self._send_notification(
                "🔓 Alarma desarmada",
                f"Desactivada desde: {source}.",
            )

    async def async_alarm_disarm(self, code: str | None = None) -> None:
        status = self._verify_pin(code, allow_duress=True)
        if status == "duress":
            await self._execute_disarm(source="Desarme bajo coacción", notify=False)
            images = await self._capture_cameras()
            await self._send_notification(
                "🆘 EMERGENCIA: CÓDIGO DE COACCIÓN",
                "Se ha desarmado la alarma utilizando el código de coacción bajo amenaza.",
                image_urls=images,
                critical=True,
            )
            return
        await self._execute_disarm(source="Código PIN", notify=True)

    async def async_alarm_arm_away(self, code: str | None = None) -> None:
        self._verify_pin(code)
        await self._arm_with_mode(
            AlarmControlPanelState.ARMED_AWAY, use_exit_delay=True, source="Panel"
        )

    async def async_alarm_arm_home(self, code: str | None = None) -> None:
        self._verify_pin(code)
        await self._arm_with_mode(
            AlarmControlPanelState.ARMED_HOME, use_exit_delay=False, source="Panel"
        )

    async def async_alarm_arm_night(self, code: str | None = None) -> None:
        self._verify_pin(code)
        await self._arm_with_mode(
            AlarmControlPanelState.ARMED_NIGHT, use_exit_delay=False, source="Panel"
        )

    async def async_alarm_arm_vacation(self, code: str | None = None) -> None:
        self._verify_pin(code)
        await self._arm_with_mode(
            AlarmControlPanelState.ARMED_VACATION, use_exit_delay=True, source="Panel"
        )

    async def async_alarm_trigger(self, code: str | None = None) -> None:
        await self._trigger_alarm()

    @callback
    def _on_sensor_change(self, event: Event) -> None:
        new_state = event.data.get("new_state")
        entity_id = event.data.get("entity_id")
        if not new_state:
            return
        active_sensors = self._get_active_sensors()
        if entity_id not in active_sensors:
            return
        area_id, area_name = active_sensors[entity_id]

        # 1. Detección de sabotaje / sensor desconectado mientras está armada
        if new_state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            if self._tamper_alert and self._attr_alarm_state in (
                AlarmControlPanelState.ARMED_AWAY,
                AlarmControlPanelState.ARMED_HOME,
                AlarmControlPanelState.ARMED_NIGHT,
                AlarmControlPanelState.ARMED_VACATION,
            ):
                sensor_name = new_state.name or entity_id
                self._log_event(f"⚠️ Sabotaje/sin señal: {sensor_name} ({area_name})")
                self.async_write_ha_state()
                self.hass.async_create_task(
                    self._send_notification(
                        "📡 Posible sabotaje o sensor sin señal",
                        f"El sensor {sensor_name} ({area_name}) ha perdido la conexión.",
                        critical=True,
                        actions=[
                            {"action": ACTION_TRIGGER, "title": "Disparar Sirena"},
                            {"action": ACTION_DISARM, "title": "Desarmar"},
                        ],
                    )
                )
            return

        if new_state.state != STATE_ON:
            return
        if self._attr_alarm_state in (
            AlarmControlPanelState.PENDING,
            AlarmControlPanelState.TRIGGERED,
        ):
            return

        is_instant = (
            self._attr_alarm_state.value in self._instant_modes
            or area_id in self._instant_areas
            or not (self._entry_delay > 0)
        )

        # Confirmación por 2 sensores distintos
        if self._require_two and not is_instant:
            now = dt_util.utcnow()
            if (
                self._first_trigger is None
                or self._first_trigger[0] == entity_id
                or (now - self._first_trigger[1]) > timedelta(seconds=self._confirm_window)
            ):
                self._first_trigger = (entity_id, now)
                return

        self._triggered_by = new_state.name or entity_id
        self._triggered_area = area_name
        self._previous_armed_state = self._attr_alarm_state
        if is_instant:
            self.hass.async_create_task(self._trigger_alarm())
        else:
            self._cancel_timer()
            self._attr_alarm_state = AlarmControlPanelState.PENDING
            self.async_write_ha_state()
            self.hass.async_create_task(self._play_on_speakers(self._pending_sound))
            self._timer_task = self.hass.async_create_task(
                self._entry_countdown(self._entry_delay)
            )

    async def async_test_alarm(
        self, silent: bool = True, auto_stop_seconds: int = 10
    ) -> None:
        """Ejecuta una prueba controlada del sistema de alarma."""
        self._cancel_timer()
        prev_state = self._attr_alarm_state
        self._triggered_by = "Prueba manual (Simulacro)"
        self._triggered_area = "Sistema"
        self._attr_alarm_state = AlarmControlPanelState.TRIGGERED
        modo_txt = "Silenciosa" if silent else "Completa con sirena"
        self._log_event(f"🧪 PRUEBA ({modo_txt})")
        self.async_write_ha_state()

        images = await self._capture_cameras()
        await self._send_notification(
            f"🧪 [SIMULACRO] Prueba de Alarma ({modo_txt})",
            "Comprobación manual: notificaciones, capturas de cámara y panel funcionando.",
            image_urls=images,
            critical=not silent,
            actions=[{"action": ACTION_DISARM, "title": "Detener Prueba"}],
        )

        if silent:
            if self._tts_entity:
                await self._speak_tts("Prueba de sistema de alarma completada correctamente.")
                await self._restore_speaker_states()
        else:
            await self._set_sirens(True)

        if auto_stop_seconds > 0:
            self._timer_task = self.hass.async_create_task(
                self._finish_test_alarm(auto_stop_seconds, prev_state)
            )

    async def _finish_test_alarm(
        self, seconds: int, restore_state: AlarmControlPanelState
    ) -> None:
        await asyncio.sleep(seconds)
        await self._set_sirens(False)
        self._triggered_by = None
        self._triggered_area = None
        self._attr_alarm_state = restore_state
        self._log_event("✅ Prueba finalizada; estado restaurado")
        self.async_write_ha_state()
