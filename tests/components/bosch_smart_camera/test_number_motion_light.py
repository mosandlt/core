"""Test the motion light sensitivity number of the Bosch Smart Camera."""

import asyncio
import logging
import math
from unittest.mock import AsyncMock

from bosch_shc_camera_client.cameras import (
    BoschCameraAuthError,
    BoschCameraConnectionError,
    BoschCameraInvalidResponseError,
    Camera,
    CameraModel,
)
from bosch_shc_camera_client.settings import MotionLighting
from bosch_shc_camera_client.states import CameraAccountStates
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from homeassistant.components.bosch_smart_camera.coordinator import SCAN_INTERVAL
from homeassistant.components.number import (
    DOMAIN as NUMBER_DOMAIN,
    NumberService,
    NumberServiceArgument,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE, EntityCategory, TargetKey
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er

from . import setup_integration
from .conftest import CAMERA_ID, CAMERAS

pytestmark = pytest.mark.usefixtures("setup_credentials")

ENTITY_ID = "number.garden_motion_light_sensitivity"
OTHER_ID = "22222222-2222-2222-2222-222222222222"


async def _set(hass: HomeAssistant, value: float) -> None:
    await hass.services.async_call(
        NUMBER_DOMAIN,
        NumberService.SET_VALUE,
        {TargetKey.ENTITY_ID: ENTITY_ID, NumberServiceArgument.VALUE: value},
        blocking=True,
    )


async def _poll(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_entity(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test the number reflects the sensitivity."""
    await setup_integration(hass, mock_config_entry)

    state = hass.states.get(ENTITY_ID)
    assert state.state == "3"
    assert state.attributes["min"] == 1
    assert state.attributes["max"] == 5
    entry = entity_registry.async_get(ENTITY_ID)
    assert entry.unique_id == f"{CAMERA_ID}_motion_light_sensitivity"
    assert entry.translation_key == "motion_light_sensitivity"
    assert entry.entity_category is EntityCategory.CONFIG


async def test_no_sensitivity(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_get_motion_lighting: AsyncMock,
) -> None:
    """Test a camera without a reported sensitivity gets no number."""
    mock_get_motion_lighting.return_value = MotionLighting(None, {})
    await setup_integration(hass, mock_config_entry)

    assert hass.states.get(ENTITY_ID) is None


async def test_other_model_not_polled(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_list_cameras: AsyncMock,
    mock_get_motion_lighting: AsyncMock,
) -> None:
    """Test a camera without a motion light is not asked for one."""
    mock_list_cameras.return_value = [
        Camera(CAMERA_ID, "Garden", "HOME_Eyes_Indoor", CameraModel.EYES_INDOOR_II, "9")
    ]
    await setup_integration(hass, mock_config_entry)

    mock_get_motion_lighting.assert_not_called()
    assert hass.states.get(ENTITY_ID) is None


async def test_set_sensitivity(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_set_motion_light_sensitivity: AsyncMock,
) -> None:
    """Test setting the sensitivity writes an integer and updates the state."""
    await setup_integration(hass, mock_config_entry)

    await _set(hass, 4.4)

    assert mock_set_motion_light_sensitivity.call_args.args[2:] == (CAMERA_ID, 4)
    assert hass.states.get(ENTITY_ID).state == "4"


async def test_set_sensitivity_failure(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_set_motion_light_sensitivity: AsyncMock,
) -> None:
    """Test a failing write raises and keeps the state."""
    mock_set_motion_light_sensitivity.side_effect = BoschCameraInvalidResponseError(
        "bad"
    )
    await setup_integration(hass, mock_config_entry)

    with pytest.raises(HomeAssistantError) as err:
        await _set(hass, 2)

    assert err.value.translation_key == "motion_light_sensitivity_failed"
    assert hass.states.get(ENTITY_ID).state == "3"


async def test_set_sensitivity_auth_error(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_set_motion_light_sensitivity: AsyncMock,
) -> None:
    """Test a rejected token raises and starts the reauthentication flow."""
    mock_set_motion_light_sensitivity.side_effect = BoschCameraAuthError("denied")
    await setup_integration(hass, mock_config_entry)

    with pytest.raises(HomeAssistantError) as err:
        await _set(hass, 2)
    await hass.async_block_till_done()

    assert err.value.translation_key == "auth_failed"
    flows = hass.config_entries.flow.async_progress()
    assert flows[0]["context"]["source"] == "reauth"


async def test_set_sensitivity_invalid(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_set_motion_light_sensitivity: AsyncMock,
) -> None:
    """Test NaN and infinity are rejected before any write."""
    await setup_integration(hass, mock_config_entry)

    with pytest.raises(ServiceValidationError) as err:
        await _set(hass, math.nan)
    assert err.value.translation_key == "invalid_motion_light_sensitivity"
    with pytest.raises(ServiceValidationError):
        await _set(hass, math.inf)
    mock_set_motion_light_sensitivity.assert_not_called()


async def test_poll_unreachable_logs_once(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_get_motion_lighting: AsyncMock,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test an unreachable camera does not fail the refresh and logs once."""
    caplog.set_level(logging.INFO)
    await setup_integration(hass, mock_config_entry)

    mock_get_motion_lighting.side_effect = BoschCameraConnectionError("down")
    await _poll(hass, freezer)
    assert hass.states.get(ENTITY_ID).state == STATE_UNAVAILABLE
    await _poll(hass, freezer)
    assert caplog.text.count("The motion light of Garden is unreachable") == 1

    mock_get_motion_lighting.side_effect = None
    await _poll(hass, freezer)
    assert hass.states.get(ENTITY_ID).state == "3"
    assert caplog.text.count("The motion light of Garden is reachable again") == 1


async def test_poll_auth_error(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_get_motion_lighting: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test a rejected token during the poll starts the reauthentication."""
    await setup_integration(hass, mock_config_entry)

    mock_get_motion_lighting.side_effect = BoschCameraAuthError("denied")
    await _poll(hass, freezer)

    assert mock_config_entry.state is ConfigEntryState.LOADED
    flows = hass.config_entries.flow.async_progress()
    assert flows[0]["context"]["source"] == "reauth"


async def test_poll_during_write_keeps_written_value(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_get_motion_lighting: AsyncMock,
    mock_set_motion_light_sensitivity: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test a poll that started before a write does not undo it."""
    await setup_integration(hass, mock_config_entry)
    release = asyncio.Event()

    async def slow(*args: object, **kwargs: object) -> MotionLighting:
        await release.wait()
        return MotionLighting(1, {})

    mock_get_motion_lighting.side_effect = slow
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await asyncio.sleep(0)

    await _set(hass, 5)
    release.set()
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == "5"

    mock_get_motion_lighting.side_effect = None
    mock_get_motion_lighting.return_value = MotionLighting(2, {})
    await _poll(hass, freezer)
    assert hass.states.get(ENTITY_ID).state == "2"


async def test_new_camera_gets_number(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_get_motion_lighting: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test a sensitivity that appears later creates the entity."""
    mock_get_motion_lighting.side_effect = BoschCameraInvalidResponseError("bad")
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(ENTITY_ID) is None

    mock_get_motion_lighting.side_effect = None
    await _poll(hass, freezer)
    assert hass.states.get(ENTITY_ID).state == "3"


async def test_camera_removed_during_write(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_set_motion_light_sensitivity: AsyncMock,
    mock_list_cameras: AsyncMock,
    mock_account_states: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test a write that finishes after the camera was removed does not fail."""
    await setup_integration(hass, mock_config_entry)

    async def remove_then_ok(*args: object, **kwargs: object) -> None:
        mock_list_cameras.return_value = []
        mock_account_states.return_value = {}
        await _poll(hass, freezer)

    mock_set_motion_light_sensitivity.side_effect = remove_then_ok
    await _set(hass, 5)

    assert hass.states.get(ENTITY_ID) is None


async def test_removed_camera_is_logged_again_when_it_returns(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_list_cameras: AsyncMock,
    mock_account_states: AsyncMock,
    mock_get_motion_lighting: AsyncMock,
    mock_set_motion_light_sensitivity: AsyncMock,
    caplog: pytest.LogCaptureFixture,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test failures stay isolated and a returning camera is logged anew."""
    other = Camera(
        OTHER_ID, "Patio", "HOME_Eyes_Outdoor", CameraModel.EYES_OUTDOOR_II, "9"
    )
    both = [*CAMERAS, other]
    mock_list_cameras.return_value = both
    mock_account_states.return_value = {
        CAMERA_ID: CameraAccountStates(False, None),
        OTHER_ID: CameraAccountStates(False, None),
    }
    await setup_integration(hass, mock_config_entry)
    await hass.services.async_call(
        NUMBER_DOMAIN,
        NumberService.SET_VALUE,
        {
            TargetKey.ENTITY_ID: "number.patio_motion_light_sensitivity",
            NumberServiceArgument.VALUE: 5,
        },
        blocking=True,
    )

    async def other_down(
        session: object, token: object, camera_id: str, **kwargs: object
    ) -> MotionLighting:
        if camera_id == OTHER_ID:
            raise BoschCameraConnectionError("down")
        return MotionLighting(3, {})

    mock_get_motion_lighting.side_effect = other_down
    message = "The motion light of Patio is unreachable"
    caplog.set_level(logging.INFO)
    await _poll(hass, freezer)
    assert caplog.text.count(message) == 1
    assert hass.states.get(ENTITY_ID).state == "3"

    mock_list_cameras.return_value = list(CAMERAS)
    await _poll(hass, freezer)
    assert hass.states.get("number.patio_motion_light_sensitivity") is None

    mock_list_cameras.return_value = both
    await _poll(hass, freezer)
    assert caplog.text.count(message) == 2
