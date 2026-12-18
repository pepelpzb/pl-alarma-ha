import os
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

DOMAIN = "pl_alarma"

def get_notify_services(hass: HomeAssistant) -> list[str]:
    services = hass.services.async_services().get("notify", {})
    return [f"notify.{srv}" for srv in services if srv != "send_message"]

def get_tag_options(hass: HomeAssistant) -> list[dict[str, str]]:
    tag_data = hass.data.get("tag")
    if not tag_data or not hasattr(tag_data, "async_items"):
        return []
    options = []
    for item in tag_data.async_items():
        tag_id = item.get("id")
        if not tag_id:
            continue
        name = item.get("name") or tag_id
        label = f"{name} ({tag_id})" if name != tag_id else tag_id
        options.append({"value": tag_id, "label": label})
    return options

def get_sound_options(hass: HomeAssistant, subfolder: str) -> list[dict[str, str]]:
    folder = hass.config.path("custom_components", DOMAIN, "sounds", subfolder)
    options = [{"value": "", "label": "Ninguno (silencio)"}]
    if os.path.isdir(folder):
        for fname in sorted(os.listdir(folder)):
            if fname.lower().endswith((".mp3", ".wav", ".ogg")):
                clean_name = os.path.splitext(fname)[0].replace("_", " ").capitalize()
                options.append({
                    "value": f"/pl_alarma_sounds/{subfolder}/{fname}",
                    "label": clean_name,
                })
    return options

def get_schema(hass: HomeAssistant, defaults: dict, aviso_opts: list, sirena_opts: list) -> vol.Schema:
    notify_options = get_notify_services(hass)

    return vol.Schema({
        vol.Optional(
            "areas_home", default=defaults.get("areas_home", [])
        ): selector.AreaSelector(selector.AreaSelectorConfig(multiple=True)),
        vol.Optional(
            "areas_away", default=defaults.get("areas_away", [])
        ): selector.AreaSelector(selector.AreaSelectorConfig(multiple=True)),
        vol.Optional(
            "areas_night", default=defaults.get("areas_night", [])
        ): selector.AreaSelector(selector.AreaSelectorConfig(multiple=True)),
        vol.Optional(
            "areas_vacation", default=defaults.get("areas_vacation", [])
        ): selector.AreaSelector(selector.AreaSelectorConfig(multiple=True)),

        vol.Optional(
            "instant_areas", default=defaults.get("instant_areas", [])
        ): selector.AreaSelector(selector.AreaSelectorConfig(multiple=True)),
        vol.Optional(
            "instant_modes", default=defaults.get("instant_modes", ["armed_night"])
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[
                    {"value": "armed_home", "label": "En Casa"},
                    {"value": "armed_away", "label": "Fuera de Casa"},
                    {"value": "armed_night", "label": "Noche"},
                    {"value": "armed_vacation", "label": "Vacaciones"},
                ],
                multiple=True,
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Optional(
            "require_two_sensors", default=defaults.get("require_two_sensors", False)
        ): bool,
        vol.Optional(
            "confirmation_window", default=defaults.get("confirmation_window", 60)
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(min=10, max=300, step=5, mode="box", unit_of_measurement="s")
        ),
        vol.Optional(
            "tamper_alert", default=defaults.get("tamper_alert", True)
        ): bool,
        vol.Optional(
            "battery_threshold", default=defaults.get("battery_threshold", 15)
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(min=0, max=50, step=5, mode="box", unit_of_measurement="%")
        ),
        vol.Optional(
            "allowed_sensors",
            default=defaults.get("allowed_sensors", []),
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="binary_sensor", multiple=True)
        ),
        vol.Optional(
            "sirens", default=defaults.get("sirens", [])
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(domain=["siren", "switch"], multiple=True)
        ),
        vol.Optional(
            "speakers", default=defaults.get("speakers", [])
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="media_player", multiple=True)
        ),
        vol.Optional(
            "speaker_volume", default=defaults.get("speaker_volume", 0.8)
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(min=0.1, max=1.0, step=0.1, mode="slider")
        ),
        vol.Optional(
            "pending_sound_url",
            default=defaults.get("pending_sound_url", aviso_opts[1]["value"] if len(aviso_opts) > 1 else ""),
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(options=aviso_opts, mode=selector.SelectSelectorMode.DROPDOWN)
        ),
        vol.Optional(
            "siren_sound_url",
            default=defaults.get("siren_sound_url", sirena_opts[1]["value"] if len(sirena_opts) > 1 else ""),
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(options=sirena_opts, mode=selector.SelectSelectorMode.DROPDOWN)
        ),
        vol.Optional(
            "tts_entity", default=defaults.get("tts_entity", "")
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="tts", multiple=False)
        ),
        vol.Optional(
            "siren_duration", default=defaults.get("siren_duration", 180)
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(min=0, max=3600, step=10, mode="box", unit_of_measurement="s")
        ),
        vol.Optional(
            "cameras", default=defaults.get("cameras", [])
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="camera", multiple=True)
        ),
        vol.Optional(
            "snapshot_retention_days", default=defaults.get("snapshot_retention_days", 7)
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(min=0, max=365, step=1, mode="box", unit_of_measurement="días")
        ),
        vol.Optional(
            "simulation_lights", default=defaults.get("simulation_lights", [])
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(domain=["light", "switch"], multiple=True)
        ),
        vol.Optional(
            "simulation_end_time", default=defaults.get("simulation_end_time", "01:00:00")
        ): selector.TimeSelector(),
        vol.Optional(
            "home_zone", default=defaults.get("home_zone", "zone.home")
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="zone", multiple=False)
        ),
        vol.Optional(
            "nfc_tags", default=defaults.get("nfc_tags", [])
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=get_tag_options(hass),
                multiple=True,
                custom_value=True,
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Optional(
            "nfc_arm_mode", default=defaults.get("nfc_arm_mode", "armed_away")
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[
                    {"value": "armed_away", "label": "Fuera de Casa"},
                    {"value": "armed_home", "label": "En Casa"},
                    {"value": "armed_night", "label": "Noche"},
                    {"value": "armed_vacation", "label": "Vacaciones"},
                ],
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Optional(
            "away_action", default=defaults.get("away_action", "notify")
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[
                    {"value": "none", "label": "No hacer nada"},
                    {"value": "notify", "label": "Enviar notificación recordatorio"},
                    {"value": "auto_arm", "label": "Armar automáticamente (Fuera de Casa)"},
                ],
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Optional(
            "arrival_trackers", default=defaults.get("arrival_trackers", [])
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(domain=["person", "device_tracker"], multiple=True)
        ),
        vol.Optional(
            "notify_targets", default=defaults.get("notify_targets", [])
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=notify_options,
                multiple=True,
                custom_value=True,
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Optional(
            "notify_arm_disarm", default=defaults.get("notify_arm_disarm", True)
        ): bool,
        vol.Optional(
            "block_arm_on_open", default=defaults.get("block_arm_on_open", True)
        ): bool,
        vol.Optional("code", default=defaults.get("code", "1234")): str,
        vol.Optional("duress_code", default=defaults.get("duress_code", "")): str,
        vol.Optional(
            "max_pin_attempts", default=defaults.get("max_pin_attempts", 3)
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(min=0, max=10, step=1, mode="box")
        ),
        vol.Optional("exit_delay", default=defaults.get("exit_delay", 30)): int,
        vol.Optional("entry_delay", default=defaults.get("entry_delay", 20)): int,
    })

class MiAlarmaConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="Alarma Casa", data=user_input)
        aviso_opts = await self.hass.async_add_executor_job(get_sound_options, self.hass, "aviso")
        sirena_opts = await self.hass.async_add_executor_job(get_sound_options, self.hass, "sirena")
        return self.async_show_form(
            step_id="user", data_schema=get_schema(self.hass, {}, aviso_opts, sirena_opts)
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        return MiAlarmaOptionsFlow(config_entry)

class MiAlarmaOptionsFlow(config_entries.OptionsFlow):
    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._config_entry = config_entry

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        current_config = {**self._config_entry.data, **self._config_entry.options}
        aviso_opts = await self.hass.async_add_executor_job(get_sound_options, self.hass, "aviso")
        sirena_opts = await self.hass.async_add_executor_job(get_sound_options, self.hass, "sirena")
        return self.async_show_form(
            step_id="init", data_schema=get_schema(self.hass, current_config, aviso_opts, sirena_opts)
        )
