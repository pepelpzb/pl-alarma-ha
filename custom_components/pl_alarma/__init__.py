from datetime import datetime, timedelta
import os
import voluptuous as vol

from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_ENTITY_ID, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_interval

DOMAIN = "pl_alarma"
PLATFORMS = [Platform.ALARM_CONTROL_PANEL]

TEST_SCHEMA = vol.Schema(
    {
        vol.Optional("silent", default=True): cv.boolean,
        vol.Optional("auto_stop_seconds", default=10): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=60)
        ),
    }
)


def cleanup_old_snapshots(folder: str, retention_days: int) -> None:
    if retention_days <= 0 or not os.path.isdir(folder):
        return
    cutoff = datetime.now().timestamp() - (retention_days * 86400)
    for filename in os.listdir(folder):
        filepath = os.path.join(folder, filename)
        if os.path.isfile(filepath) and os.path.getmtime(filepath) < cutoff:
            try:
                os.remove(filepath)
            except OSError:
                pass


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.setdefault(DOMAIN, {})

    # Exponer carpeta interna /sounds como /pl_alarma_sounds
    sounds_path = hass.config.path("custom_components", DOMAIN, "sounds")
    await hass.async_add_executor_job(
        lambda: os.makedirs(os.path.join(sounds_path, "aviso"), exist_ok=True)
    )
    await hass.async_add_executor_job(
        lambda: os.makedirs(os.path.join(sounds_path, "sirena"), exist_ok=True)
    )

    if not hass.data[DOMAIN].get("static_registered"):
        await hass.http.async_register_static_paths(
            [StaticPathConfig("/pl_alarma_sounds", sounds_path, cache_headers=False)]
        )
        hass.data[DOMAIN]["static_registered"] = True

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(update_listener))

    # Limpieza periódica de capturas antiguas
    config = {**entry.data, **entry.options}
    retention_days = int(config.get("snapshot_retention_days", 7))
    snapshots_folder = hass.config.path("www", "alarma_capturas")

    await hass.async_add_executor_job(
        cleanup_old_snapshots, snapshots_folder, retention_days
    )

    async def periodic_cleanup(_now) -> None:
        await hass.async_add_executor_job(
            cleanup_old_snapshots, snapshots_folder, retention_days
        )

    entry.async_on_unload(
        async_track_time_interval(hass, periodic_cleanup, timedelta(hours=24))
    )

    # Servicios de bypass temporal
    async def handle_bypass(call: ServiceCall) -> None:
        entity_ids = call.data[ATTR_ENTITY_ID]
        for panel in hass.data[DOMAIN].values():
            if hasattr(panel, "add_bypass"):
                panel.add_bypass(entity_ids)

    async def handle_clear_bypass(call: ServiceCall) -> None:
        for panel in hass.data[DOMAIN].values():
            if hasattr(panel, "clear_bypass"):
                panel.clear_bypass()

    if not hass.services.has_service(DOMAIN, "bypass_sensors"):
        hass.services.async_register(
            DOMAIN,
            "bypass_sensors",
            handle_bypass,
            schema=vol.Schema({vol.Required(ATTR_ENTITY_ID): cv.entity_ids}),
        )
    if not hass.services.has_service(DOMAIN, "clear_bypass"):
        hass.services.async_register(DOMAIN, "clear_bypass", handle_clear_bypass)

    # Servicio de simulacro de alarma
    async def handle_test_alarm(call: ServiceCall) -> None:
        silent = call.data.get("silent", True)
        auto_stop = call.data.get("auto_stop_seconds", 10)
        for entity in hass.data.get(DOMAIN, {}).values():
            if hasattr(entity, "async_test_alarm"):
                await entity.async_test_alarm(silent=silent, auto_stop_seconds=auto_stop)

    if not hass.services.has_service(DOMAIN, "test_alarm"):
        hass.services.async_register(
            DOMAIN, "test_alarm", handle_test_alarm, schema=TEST_SCHEMA
        )

    return True


async def update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
