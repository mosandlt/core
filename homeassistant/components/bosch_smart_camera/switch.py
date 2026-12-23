"""Switch platform for the Bosch Smart Camera integration."""

from typing import Any, override

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import BoschCameraConfigEntry, BoschCameraCoordinator
from .entity import BoschCameraEntity

# Serialize the cloud writes.
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BoschCameraConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switches of the cameras."""
    coordinator = entry.runtime_data
    known: set[str] = set()
    known_intrusion: set[str] = set()

    @callback
    def _add_new_cameras() -> None:
        # Forget removed cameras so one that comes back gets a new entity.
        known.intersection_update(coordinator.data)
        new = set(coordinator.data) - known
        known.update(new)
        known_intrusion.intersection_update(coordinator.data)
        new_intrusion = set(coordinator.intrusion_states) - known_intrusion
        known_intrusion.update(new_intrusion)
        entities: list[SwitchEntity] = [
            switch(coordinator, camera_id)
            for camera_id in new
            for switch in (
                BoschPrivacyModeSwitch,
                BoschNotificationsSwitch,
                BoschMotionDetectionSwitch,
            )
        ]
        entities.extend(
            BoschIntrusionDetectionSwitch(coordinator, camera_id)
            for camera_id in new_intrusion
        )
        async_add_entities(entities)

    entry.async_on_unload(coordinator.async_add_listener(_add_new_cameras))
    _add_new_cameras()


class BoschPrivacyModeSwitch(BoschCameraEntity, SwitchEntity):
    """Privacy mode of a camera."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "privacy_mode"

    def __init__(self, coordinator: BoschCameraCoordinator, camera_id: str) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, camera_id)
        self._attr_unique_id = f"{camera_id}_privacy_mode"

    @property
    @override
    def available(self) -> bool:
        """Return whether the camera reports a privacy mode."""
        state = self.coordinator.account_states.get(self._camera_id)
        return (
            super().available
            and self._camera_id in self.coordinator.data
            and state is not None
            and state.privacy_mode is not None
        )

    @property
    @override
    def is_on(self) -> bool | None:
        """Return whether the privacy mode is on."""
        state = self.coordinator.account_states.get(self._camera_id)
        return None if state is None else state.privacy_mode

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the privacy mode on."""
        await self.coordinator.async_set_privacy_mode(self._camera_id, True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the privacy mode off."""
        await self.coordinator.async_set_privacy_mode(self._camera_id, False)


class BoschNotificationsSwitch(BoschCameraEntity, SwitchEntity):
    """Push notifications of a camera."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "notifications"

    def __init__(self, coordinator: BoschCameraCoordinator, camera_id: str) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, camera_id)
        self._attr_unique_id = f"{camera_id}_notifications"

    @property
    @override
    def available(self) -> bool:
        """Return whether the camera reports a notifications state."""
        state = self.coordinator.account_states.get(self._camera_id)
        return (
            super().available
            and self._camera_id in self.coordinator.data
            and state is not None
            and state.notifications_enabled is not None
        )

    @property
    @override
    def is_on(self) -> bool | None:
        """Return whether the push notifications are on."""
        state = self.coordinator.account_states.get(self._camera_id)
        return None if state is None else state.notifications_enabled

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the push notifications on."""
        await self.coordinator.async_set_notifications(self._camera_id, True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the push notifications off."""
        await self.coordinator.async_set_notifications(self._camera_id, False)


class BoschMotionDetectionSwitch(BoschCameraEntity, SwitchEntity):
    """Motion detection of a camera."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "motion_detection"

    def __init__(self, coordinator: BoschCameraCoordinator, camera_id: str) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, camera_id)
        self._attr_unique_id = f"{camera_id}_motion_detection"

    @property
    @override
    def available(self) -> bool:
        """Return whether the camera reports a motion detection state."""
        return (
            super().available
            and self._camera_id in self.coordinator.data
            and self._camera_id in self.coordinator.motion_states
        )

    @property
    @override
    def is_on(self) -> bool | None:
        """Return whether the motion detection is on."""
        return self.coordinator.motion_states.get(self._camera_id)

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the motion detection on."""
        await self.coordinator.async_set_motion_detection(self._camera_id, True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the motion detection off."""
        await self.coordinator.async_set_motion_detection(self._camera_id, False)


class BoschIntrusionDetectionSwitch(BoschCameraEntity, SwitchEntity):
    """Intrusion detection of a camera."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "intrusion_detection"

    def __init__(self, coordinator: BoschCameraCoordinator, camera_id: str) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, camera_id)
        self._attr_unique_id = f"{camera_id}_intrusion_detection"

    @property
    @override
    def available(self) -> bool:
        """Return whether the camera reports an intrusion detection state."""
        return (
            super().available
            and self._camera_id in self.coordinator.data
            and self._camera_id in self.coordinator.intrusion_states
        )

    @property
    @override
    def is_on(self) -> bool | None:
        """Return whether the intrusion detection is on."""
        return self.coordinator.intrusion_states.get(self._camera_id)

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the intrusion detection on."""
        await self.coordinator.async_set_intrusion_detection(self._camera_id, True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the intrusion detection off."""
        await self.coordinator.async_set_intrusion_detection(self._camera_id, False)
