from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pulumi
import pytest
from pulumi.runtime import mocks

from pulumi_reolink.provider import ReolinkDevice, _connect, _ReolinkDeviceProvider, _resource_id

BASE_PROPS = {
    "host": "10.0.0.5",
    "port": None,
    "username": "admin",
    "password": "secret",
}


def _fake_host() -> MagicMock:
    host = MagicMock()
    host.login = AsyncMock()
    host.logout = AsyncMock()
    host.get_host_data = AsyncMock()
    host.get_states = AsyncMock()
    host.status_led_enabled.return_value = True
    host.set_status_led = AsyncMock()
    host.ir_enabled.return_value = True
    host.set_ir_lights = AsyncMock()
    return host


def test_resource_id_uses_host_and_port() -> None:
    assert _resource_id({"host": "10.0.0.5", "port": 443}) == "10.0.0.5:443"


def test_resource_id_defaults_port_when_unset() -> None:
    assert _resource_id({"host": "10.0.0.5", "port": None}) == "10.0.0.5:default"


@patch("pulumi_reolink.provider.Host")
def test_create_applies_settings_logs_in_and_out(mock_host_cls: MagicMock) -> None:
    host = _fake_host()
    mock_host_cls.return_value = host

    provider = _ReolinkDeviceProvider()
    result = provider.create({**BASE_PROPS, "settings": {"status_led": False}})

    host.login.assert_awaited_once()
    host.get_host_data.assert_awaited_once()
    assert host.get_states.await_count == 2
    host.set_status_led.assert_awaited_once_with(0, False)
    host.logout.assert_awaited_once()
    assert result.id == "10.0.0.5:default"
    assert result.outs is not None
    assert result.outs["settings"] == {"status_led": True}


@patch("pulumi_reolink.provider.Host")
def test_create_without_settings_only_queries_initial_states(mock_host_cls: MagicMock) -> None:
    host = _fake_host()
    mock_host_cls.return_value = host

    provider = _ReolinkDeviceProvider()
    result = provider.create({**BASE_PROPS, "settings": {}})

    host.get_states.assert_awaited_once()
    assert result.outs is not None
    assert result.outs["settings"] == {}


@patch("pulumi_reolink.provider.Host")
def test_read_returns_current_settings(mock_host_cls: MagicMock) -> None:
    host = _fake_host()
    mock_host_cls.return_value = host

    provider = _ReolinkDeviceProvider()
    result = provider.read("10.0.0.5:default", {**BASE_PROPS, "settings": {"status_led": True}})

    host.get_states.assert_awaited_once()
    assert result.outs is not None
    assert result.outs["settings"] == {"status_led": True}


@patch("pulumi_reolink.provider.Host")
def test_update_only_applies_changed_settings(mock_host_cls: MagicMock) -> None:
    host = _fake_host()
    mock_host_cls.return_value = host

    provider = _ReolinkDeviceProvider()
    result = provider.update(
        "10.0.0.5:default",
        {**BASE_PROPS, "settings": {"status_led": True, "ir_lights": False}},
        {**BASE_PROPS, "settings": {"status_led": True, "ir_lights": True}},
    )

    host.set_ir_lights.assert_awaited_once_with(0, True)
    host.set_status_led.assert_not_awaited()
    assert host.get_states.await_count == 2
    assert result.outs is not None
    assert result.outs["settings"] == {"status_led": True, "ir_lights": True}


@patch("pulumi_reolink.provider.Host")
def test_update_without_changes_only_queries_initial_states(mock_host_cls: MagicMock) -> None:
    host = _fake_host()
    mock_host_cls.return_value = host

    provider = _ReolinkDeviceProvider()
    result = provider.update(
        "10.0.0.5:default",
        {**BASE_PROPS, "settings": {"status_led": True}},
        {**BASE_PROPS, "settings": {"status_led": True}},
    )

    host.get_states.assert_awaited_once()
    assert result.outs is not None
    assert result.outs["settings"] == {"status_led": True}


@patch("pulumi_reolink.provider.Host")
async def test_connect_logs_out_on_get_host_data_error(mock_host_cls: MagicMock) -> None:
    host = _fake_host()
    host.get_host_data.side_effect = RuntimeError("network error")
    mock_host_cls.return_value = host

    with pytest.raises(RuntimeError, match="network error"):
        await _connect("10.0.0.5", None, "admin", "secret")

    host.login.assert_awaited_once()
    host.get_host_data.assert_awaited_once()
    host.logout.assert_awaited_once()


@patch("pulumi_reolink.provider.Host")
async def test_connect_logs_out_on_get_states_error(mock_host_cls: MagicMock) -> None:
    host = _fake_host()
    host.get_states.side_effect = RuntimeError("states failed")
    mock_host_cls.return_value = host

    with pytest.raises(RuntimeError, match="states failed"):
        await _connect("10.0.0.5", None, "admin", "secret")

    host.login.assert_awaited_once()
    host.get_host_data.assert_awaited_once()
    host.get_states.assert_awaited_once()
    host.logout.assert_awaited_once()


def test_delete_is_a_noop() -> None:
    provider = _ReolinkDeviceProvider()
    assert provider.delete("id", {}) is None


def test_diff_flags_host_change_as_replace() -> None:
    provider = _ReolinkDeviceProvider()
    result = provider.diff(
        "id",
        {**BASE_PROPS, "settings": {}},
        {**BASE_PROPS, "host": "10.0.0.6", "settings": {}},
    )
    assert result.changes is True
    assert result.replaces == ["host"]


def test_diff_flags_settings_change_without_replace() -> None:
    provider = _ReolinkDeviceProvider()
    result = provider.diff(
        "id",
        {**BASE_PROPS, "settings": {"status_led": True}},
        {**BASE_PROPS, "settings": {"status_led": False}},
    )
    assert result.changes is True
    assert result.replaces == []


def test_diff_reports_no_changes_for_identical_props() -> None:
    provider = _ReolinkDeviceProvider()
    props = {**BASE_PROPS, "settings": {"status_led": True}}
    result = provider.diff("id", props, dict(props))
    assert result.changes is False


def test_diff_flags_channel_change_as_replace() -> None:
    provider = _ReolinkDeviceProvider()
    result = provider.diff(
        "id",
        {**BASE_PROPS, "channel": 0, "settings": {}},
        {**BASE_PROPS, "channel": 1, "settings": {}},
    )
    assert result.changes is True
    assert result.replaces == ["channel"]


def test_diff_treats_unset_channel_as_channel_zero() -> None:
    provider = _ReolinkDeviceProvider()
    result = provider.diff(
        "id",
        {**BASE_PROPS, "settings": {}},
        {**BASE_PROPS, "channel": 0, "settings": {}},
    )
    assert result.changes is False
    assert result.replaces == []


@patch("pulumi_reolink.provider.Host")
def test_create_applies_and_reads_settings_on_given_channel(mock_host_cls: MagicMock) -> None:
    host = _fake_host()
    mock_host_cls.return_value = host

    provider = _ReolinkDeviceProvider()
    provider.create({**BASE_PROPS, "channel": 2, "settings": {"status_led": False}})

    host.set_status_led.assert_awaited_once_with(2, False)
    host.status_led_enabled.assert_called_once_with(2)


@patch("pulumi_reolink.provider.Host")
def test_update_and_read_use_given_channel(mock_host_cls: MagicMock) -> None:
    host = _fake_host()
    mock_host_cls.return_value = host

    provider = _ReolinkDeviceProvider()
    props = {**BASE_PROPS, "channel": 3}
    provider.update(
        "id",
        {**props, "settings": {"ir_lights": False}},
        {**props, "settings": {"ir_lights": True}},
    )
    host.set_ir_lights.assert_awaited_once_with(3, True)
    host.ir_enabled.assert_called_with(3)

    host.status_led_enabled.reset_mock()
    provider.read("id", {**props, "settings": {"status_led": True}})
    host.status_led_enabled.assert_called_once_with(3)


class _RecordingMocks(mocks.Mocks):
    def __init__(self) -> None:
        self.seen_inputs: dict[str, Any] = {}

    def new_resource(self, args: mocks.MockResourceArgs) -> tuple[str, dict[str, Any]]:
        self.seen_inputs = args.inputs
        return f"{args.name}_id", args.inputs

    def call(self, args: mocks.MockCallArgs) -> tuple[dict[str, Any], None]:
        return {}, None


@pulumi.runtime.test
def test_reolink_device_registers_with_expected_inputs() -> pulumi.Output[Any]:
    my_mocks = _RecordingMocks()
    pulumi.runtime.set_mocks(my_mocks)
    device = ReolinkDevice("cam", host="10.0.0.5", username="admin", password="secret")

    def check(host: str) -> None:
        assert host == "10.0.0.5"
        assert my_mocks.seen_inputs["host"] == "10.0.0.5"
        assert my_mocks.seen_inputs["username"] == "admin"

    return device.host.apply(check)
