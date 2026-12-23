"""Sensor platform for the Bosch Smart Camera integration."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import override

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import BoschCameraConfigEntry, BoschSensorCoordinator

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class BoschSensorDescription(SensorEntityDescription):
    """Describe a camera sensor."""

    value_fn: Callable[[float], float]


SENSORS = (
    BoschSensorDescription(
        key="wifi_signal_strength",
        translation_key="wifi_signal_strength",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=int,
    ),
    BoschSensorDescription(
        key="ambient_light",
        translation_key="ambient_light",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        # The camera reports the level as a fraction of 1.
        value_fn=lambda level: round(level * 100),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BoschCameraConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors of the cameras."""
    cameras = entry.runtime_data
    coordinator = BoschSensorCoordinator(hass, entry, cameras)
    await coordinator.async_refresh()
    known: set[str] = set()

    @callback
    def _add_new_sensors() -> None:
        # Forget removed cameras so one that comes back gets a new entity.
        known.intersection_update(cameras.data)
        new = set(cameras.data) - known
        known.update(new)
        async_add_entities(
            BoschSensor(coordinator, camera_id, cameras.data[camera_id].title, desc)
            for camera_id in new
            for desc in SENSORS
        )

    entry.async_on_unload(cameras.async_add_listener(_add_new_sensors))
    _add_new_sensors()


class BoschSensor(CoordinatorEntity[BoschSensorCoordinator], SensorEntity):
    """A sensor reading of a camera."""

    _attr_has_entity_name = True
    entity_description: BoschSensorDescription

    def __init__(
        self,
        coordinator: BoschSensorCoordinator,
        camera_id: str,
        title: str,
        description: BoschSensorDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, (camera_id, description.key))
        self.entity_description = description
        self._camera_id = camera_id
        self._attr_unique_id = f"{camera_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, camera_id)}, manufacturer="Bosch", name=title
        )

    @property
    @override
    def available(self) -> bool:
        """Return whether the last poll returned a value for this sensor."""
        return (
            super().available
            and self.entity_description.key
            in self.coordinator.data.get(self._camera_id, {})
        )

    @property
    @override
    def native_value(self) -> float | None:
        """Return the reading."""
        value = self.coordinator.data[self._camera_id][self.entity_description.key]
        return None if value is None else self.entity_description.value_fn(value)
