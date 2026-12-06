from unittest.mock import MagicMock

from custom_components.intesisaccloud import DOMAIN
from custom_components.intesisaccloud.fan import IntesisZoneFan, async_setup_entry


async def test_fan_setup_discovery(hass, mock_controller):
    """Test discovery of zone fans."""
    device_id = "12345"
    device_info = {
        "name": "Test AC",
        "number_of_zones": 3,
        "zone_status_1": 1,      # On
        "zone_status_2": 0,      # Off
        "zone_status_3": 7,      # Spill (should be skipped)
    }

    mock_controller.get_devices.return_value = {device_id: device_info}

    # Create Mock Manager
    mock_manager = MagicMock()
    mock_manager.controller = mock_controller
    mock_manager.get_devices.return_value = {device_id: device_info}
    # Manager is passed in via hass.data
    hass.data[DOMAIN] = {"controller": {"test_entry": mock_manager}}

    async_add_entities = MagicMock()
    config_entry = MagicMock()
    config_entry.unique_id = "test_entry"

    await async_setup_entry(hass, config_entry, async_add_entities)

    # Verify we added entities
    assert async_add_entities.call_count == 1
    entities = async_add_entities.call_args[0][0]

    # We expect 2 entities (Zone 1 and Zone 2), Zone 3 is spill
    assert len(entities) == 2
    assert entities[0].unique_id == "12345_zone_1"
    assert entities[1].unique_id == "12345_zone_2"
    assert entities[0].name == "Test AC Zone 1"
    assert entities[1].name == "Test AC Zone 2"

async def test_fan_operations(hass, mock_controller):
    """Test turn on/off operations."""
    device_id = "12345"
    zone_index = 1

    # Mock devices for __init__
    mock_controller.get_devices.return_value = {device_id: {"name": "Test AC"}}

    mock_manager = MagicMock()
    mock_manager.controller = mock_controller

    entity = IntesisZoneFan(mock_manager, device_id, zone_index, 1)
    entity.hass = hass
    entity.async_write_ha_state = MagicMock()

    # Test Turn On (direct call, no args)
    await entity.async_turn_on()
    mock_controller.set_zone_status.assert_called_with(device_id, zone_index, 'on')
    assert entity.is_on is True

    # Test Turn On the way HA's fan service dispatcher actually calls it —
    # it passes percentage and preset_mode as positional args even when None
    mock_controller.set_zone_status.reset_mock()
    await entity.async_turn_on(None, None)
    mock_controller.set_zone_status.assert_called_with(device_id, zone_index, 'on')
    assert entity.is_on is True

    # Test Turn Off
    await entity.async_turn_off()
    mock_controller.set_zone_status.assert_called_with(device_id, zone_index, 'off')
    assert entity.is_on is False

    # Simulate an update callback where the controller still reports the old state (1 / on).
    # The fan should hold optimistic state (False / off) and NOT bounce back to on.
    mock_controller.get_devices.return_value = {
        device_id: {"name": "Test AC", f"zone_status_{zone_index}": 1}
    }
    entity.async_schedule_update_ha_state = MagicMock()
    await entity.async_update_callback(device_id)
    assert entity.is_on is False

    # When the controller catches up and reports 0 (matching optimistic False / off),
    # the optimistic lock is cleared.
    mock_controller.get_devices.return_value = {
        device_id: {"name": "Test AC", f"zone_status_{zone_index}": 0}
    }
    await entity.async_update_callback(device_id)
    assert entity.is_on is False
    assert entity._is_on is None

async def test_fan_state(hass, mock_controller):
    """Test fan state reporting."""
    device_id = "12345"
    zone_index = 1

    # Mock devices for __init__
    mock_controller.get_devices.return_value = {device_id: {"name": "Test AC"}}

    mock_manager = MagicMock()
    mock_manager.controller = mock_controller

    entity = IntesisZoneFan(mock_manager, device_id, zone_index, 1)

    # Test On (1)
    mock_controller.get_devices.return_value = {device_id: {"zone_status_1": 1}}
    assert entity.is_on is True


    # Test Off (0)
    mock_controller.get_devices.return_value = {device_id: {"zone_status_1": 0}}
    assert entity.is_on is False

    # Test Spill (7) - even if we don't create it, checking logic just in case
    mock_controller.get_devices.return_value = {device_id: {"zone_status_1": 7}}
    assert entity.is_on is True

    # Test 'on' string
    mock_controller.get_devices.return_value = {device_id: {"zone_status_1": "on"}}
    assert entity.is_on is True


async def test_fan_availability_follows_controller(hass, mock_controller):
    """Zone fans are unavailable when the controller stops delivering state."""
    from custom_components.intesisaccloud.fan import IntesisZoneFan

    mock_controller.get_devices.return_value = {"123": {"name": "AC"}}
    manager = MagicMock()
    manager.controller = mock_controller
    fan = IntesisZoneFan(manager, "123", 1, 1)

    mock_controller.is_available = True
    assert fan.available
    mock_controller.is_available = False
    assert not fan.available


async def test_fan_device_info_coerces_model_to_str(mock_controller):
    """Test device_info coerces integer model to string and handles missing/None."""
    device_id = "12345"
    manager = MagicMock()
    manager.controller = mock_controller

    mock_controller.get_devices.return_value = {
        device_id: {"name": "Test AC", "model": 137}
    }
    fan = IntesisZoneFan(manager, device_id, 1, 1)
    assert isinstance(fan.device_info["model"], str)
    assert fan.device_info["model"] == "137"

    mock_controller.get_devices.return_value = {
        device_id: {"name": "Test AC", "model": None}
    }
    assert fan.device_info["model"] is None

    mock_controller.get_devices.return_value = {device_id: {"name": "Test AC"}}
    assert fan.device_info["model"] is None

    mock_controller.get_devices.return_value = {}
    assert fan.device_info["model"] is None
