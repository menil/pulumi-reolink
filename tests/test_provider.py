from unittest.mock import AsyncMock, MagicMock

import pytest
from reolink_aio.exceptions import NotSupportedError

from pulumi_reolink import provider
from pulumi_reolink.provider import (
    CAPABILITY_BY_ALIAS,
    UnsupportedSettingError,
    apply_setting,
    read_setting,
    redact_secrets,
)

# push_notifications/recording/ftp_recording/email_notifications/buzzer are
# queried device-wide (channel=None) rather than per-channel -- see
# _device_level_getter's docstring -- so they need distinct expectations
# from the rest of GETTER_CASES/CAPABILITY_BY_ALIAS below.
DEVICE_LEVEL_ALIASES = {
    "push_notifications",
    "recording",
    "ftp_recording",
    "email_notifications",
    "buzzer",
}

GETTER_CASES = {
    "status_led": "status_led_enabled",
    "ir_lights": "ir_enabled",
    "motion_sensitivity": "md_sensitivity",
    "ptz_guard_enabled": "ptz_guard_enabled",
    "hdr": "HDR_state",
    "daynight_mode": "daynight_state",
    "audio_recording": "audio_record",
    "privacy_mask": "privacy_mask_enabled",
    "speaker_volume": "volume",
    "zoom": "get_zoom",
    "focus": "get_focus",
    "doorbell_quick_reply_message": "quick_reply_file",
    "doorbell_quick_reply_time": "quick_reply_time",
    "doorbell_button_sound": "doorbell_button_sound",
    "doorbell_led": "doorbell_led",
    "daynight_threshold": "daynight_threshold",
    "backlight_mode": "backlight_state",
    "post_recording_time": "post_recording_time",
    "spotlight_state": "whiteled_state",
    "spotlight_mode": "whiteled_mode",
    "spotlight_brightness": "whiteled_brightness",
    "auto_track_disappear_time": "auto_track_disappear_time",
    "auto_track_stop_time": "auto_track_stop_time",
}

DEVICE_LEVEL_GETTER_CASES = {
    "push_notifications": "push_enabled",
    "recording": "recording_enabled",
    "ftp_recording": "ftp_enabled",
    "email_notifications": "email_enabled",
    "buzzer": "buzzer_enabled",
}


@pytest.mark.parametrize(("alias", "getter_attr"), GETTER_CASES.items())
def test_read_setting_known_alias_calls_getter(alias: str, getter_attr: str) -> None:
    host = MagicMock()
    getattr(host, getter_attr).return_value = "sentinel"

    assert read_setting(host, 3, alias) == "sentinel"

    getattr(host, getter_attr).assert_called_once_with(3)


@pytest.mark.parametrize(("alias", "getter_attr"), DEVICE_LEVEL_GETTER_CASES.items())
def test_read_setting_device_level_alias_calls_getter_with_none_channel(
    alias: str, getter_attr: str
) -> None:
    """Found on real hardware: a standalone (non-NVR) camera's FTP upload
    setting was visible and working in Home Assistant, but reported as
    unsupported here, because we queried it per-channel (channel=0) instead
    of device-wide (channel=None) -- reolink-aio treats these as genuinely
    different flags (buzzer_enabled() checks "scheduleEnable" for an int
    channel, the plain "enable" flag for None)."""
    host = MagicMock()
    getattr(host, getter_attr).return_value = "sentinel"

    assert read_setting(host, 3, alias) == "sentinel"

    getattr(host, getter_attr).assert_called_once_with(None)


@pytest.mark.parametrize(
    ("alias", "capability"),
    [
        (alias, cap)
        for alias, cap in CAPABILITY_BY_ALIAS.items()
        if alias not in DEVICE_LEVEL_ALIASES
    ],
)
def test_read_setting_raises_unsupported_when_capability_not_reported(
    alias: str, capability: str
) -> None:
    """Found on real hardware: HDR_state() returned a plausible value (0)
    even though the camera model has no ISP HDR control at all, which
    set_HDR() then rejected on `pulumi up` regardless of value. Checking
    host.supported(channel, capability) up front -- the same check set_HDR()
    itself uses, and the pattern Home Assistant's reolink integration uses
    to decide whether to expose a control at all -- keeps an unsupported
    setting from being read (and so captured by bootstrap) in the first
    place."""
    host = MagicMock()
    host.supported.return_value = False

    with pytest.raises(UnsupportedSettingError):
        read_setting(host, 0, alias)

    host.supported.assert_called_once_with(0, capability)


@pytest.mark.parametrize(
    ("alias", "capability"),
    [(alias, cap) for alias, cap in CAPABILITY_BY_ALIAS.items() if alias in DEVICE_LEVEL_ALIASES],
)
def test_read_setting_device_level_alias_raises_unsupported_when_capability_not_reported(
    alias: str, capability: str
) -> None:
    host = MagicMock()
    host.supported.return_value = False

    with pytest.raises(UnsupportedSettingError):
        read_setting(host, 0, alias)

    host.supported.assert_called_once_with(None, capability)


def test_read_setting_returns_value_when_capability_reported_supported() -> None:
    host = MagicMock()
    host.supported.return_value = True
    host.status_led_enabled.return_value = True

    assert read_setting(host, 0, "status_led") is True


async def test_apply_setting_status_led_forwards_value_positionally() -> None:
    host = MagicMock()
    host.set_status_led = AsyncMock()

    await apply_setting(host, 1, "status_led", "Auto")

    host.set_status_led.assert_awaited_once_with(1, "Auto")


async def test_apply_setting_ir_lights_forwards_value_positionally() -> None:
    host = MagicMock()
    host.set_ir_lights = AsyncMock()

    await apply_setting(host, 1, "ir_lights", True)

    host.set_ir_lights.assert_awaited_once_with(1, True)


async def test_apply_setting_push_notifications_forwards_value_with_none_channel() -> None:
    host = MagicMock()
    host.set_push = AsyncMock()

    await apply_setting(host, 1, "push_notifications", False)

    host.set_push.assert_awaited_once_with(None, False)


async def test_apply_setting_recording_forwards_value_with_none_channel() -> None:
    host = MagicMock()
    host.set_recording = AsyncMock()

    await apply_setting(host, 1, "recording", True)

    host.set_recording.assert_awaited_once_with(None, True)


async def test_apply_setting_motion_sensitivity_forwards_value_positionally() -> None:
    host = MagicMock()
    host.set_md_sensitivity = AsyncMock()

    await apply_setting(host, 1, "motion_sensitivity", 25)

    host.set_md_sensitivity.assert_awaited_once_with(1, 25)


async def test_apply_setting_ptz_guard_uses_enable_keyword() -> None:
    host = MagicMock()
    host.set_ptz_guard = AsyncMock()

    await apply_setting(host, 1, "ptz_guard_enabled", True)

    host.set_ptz_guard.assert_awaited_once_with(1, enable=True)


@pytest.mark.parametrize(
    ("alias", "setter_attr", "value", "expected_kwargs"),
    [
        ("hdr", "set_HDR", True, {}),
        ("daynight_mode", "set_daynight", "Auto", {}),
        ("audio_recording", "set_audio", True, {}),
        ("privacy_mask", "set_privacy_mask", True, {}),
        ("speaker_volume", "set_volume", 50, {"volume": 50}),
        ("zoom", "set_zoom", 10, {}),
        ("focus", "set_focus", 100, {}),
        ("doorbell_button_sound", "set_volume", True, {"doorbell_button_sound": True}),
        ("doorbell_quick_reply_message", "set_quick_reply", 5, {"file_id": 5}),
        ("doorbell_quick_reply_time", "set_quick_reply", 30, {"time": 30}),
        ("daynight_threshold", "set_daynight_threshold", 50, {}),
        ("backlight_mode", "set_backlight", "Off", {}),
        ("post_recording_time", "set_post_recording_time", "15 Seconds", {}),
        ("spotlight_state", "set_whiteled", True, {"state": True}),
        ("spotlight_mode", "set_whiteled", 1, {"mode": 1}),
        ("spotlight_brightness", "set_whiteled", 80, {"brightness": 80}),
        ("auto_track_disappear_time", "set_auto_tracking", 10, {"disappear_time": 10}),
        ("auto_track_stop_time", "set_auto_tracking", 20, {"stop_time": 20}),
    ],
)
async def test_apply_setting_forwards_new_settings_correctly(
    alias: str, setter_attr: str, value: object, expected_kwargs: dict[str, object]
) -> None:
    host = MagicMock()
    setattr(host, setter_attr, AsyncMock())

    await apply_setting(host, 1, alias, value)

    if expected_kwargs:
        getattr(host, setter_attr).assert_awaited_once_with(1, **expected_kwargs)
    else:
        getattr(host, setter_attr).assert_awaited_once_with(1, value)


@pytest.mark.parametrize(
    ("alias", "setter_attr", "value"),
    [
        ("ftp_recording", "set_ftp", True),
        ("email_notifications", "set_email", False),
        ("buzzer", "set_buzzer", False),
    ],
)
async def test_apply_setting_device_level_alias_forwards_value_with_none_channel(
    alias: str, setter_attr: str, value: object
) -> None:
    host = MagicMock()
    setattr(host, setter_attr, AsyncMock())

    await apply_setting(host, 1, alias, value)

    getattr(host, setter_attr).assert_awaited_once_with(None, value)


@pytest.mark.parametrize(
    ("alias", "ai_type"),
    [
        ("ai_animal_sensitivity", "dog_cat"),
        ("ai_person_sensitivity", "people"),
        ("baby_cry_sensitivity", "cry"),
        ("ai_vehicle_sensitivity", "vehicle"),
        ("ai_package_sensitivity", "package"),
    ],
)
async def test_apply_setting_ai_sensitivity_forwards_value_and_ai_type(
    alias: str, ai_type: str
) -> None:
    host = MagicMock()
    host.set_ai_sensitivity = AsyncMock()

    await apply_setting(host, 1, alias, 60)

    host.set_ai_sensitivity.assert_awaited_once_with(1, 60, ai_type=ai_type)


@pytest.mark.parametrize(
    ("alias", "ai_type"),
    [
        ("ai_person_delay", "people"),
        ("ai_vehicle_delay", "vehicle"),
        ("ai_animal_delay", "dog_cat"),
    ],
)
async def test_apply_setting_ai_delay_forwards_value_and_ai_type(alias: str, ai_type: str) -> None:
    host = MagicMock()
    host.set_ai_delay = AsyncMock()

    await apply_setting(host, 1, alias, 4)

    host.set_ai_delay.assert_awaited_once_with(1, 4, ai_type=ai_type)


async def test_apply_setting_auto_tracking_uses_enable_keyword() -> None:
    host = MagicMock()
    host.set_auto_tracking = AsyncMock()

    await apply_setting(host, 1, "auto_tracking", True)

    host.set_auto_tracking.assert_awaited_once_with(1, enable=True)


async def test_apply_setting_guard_return_time_uses_time_keyword() -> None:
    host = MagicMock()
    host.set_ptz_guard = AsyncMock()

    await apply_setting(host, 1, "guard_return_time", 90)

    host.set_ptz_guard.assert_awaited_once_with(1, time=90)


async def test_apply_setting_privacy_mode_forwards_value_via_baichuan() -> None:
    host = MagicMock()
    host.baichuan.set_privacy_mode = AsyncMock()

    await apply_setting(host, 1, "privacy_mode", True)

    host.baichuan.set_privacy_mode.assert_awaited_once_with(1, enable=True)


async def test_apply_setting_siren_on_event_forwards_value_positionally() -> None:
    host = MagicMock()
    host.set_audio_alarm = AsyncMock()

    await apply_setting(host, 1, "siren_on_event", True)

    host.set_audio_alarm.assert_awaited_once_with(1, True)


async def test_apply_setting_doorbell_led_uses_doorbell_keyword() -> None:
    """doorbell_led shares set_status_led() with status_led -- disambiguated
    by the doorbell=True keyword -- so it needs its own test rather than
    fitting the plain-positional or all-kwargs parametrized cases."""
    host = MagicMock()
    host.set_status_led = AsyncMock()

    await apply_setting(host, 1, "doorbell_led", "Auto")

    host.set_status_led.assert_awaited_once_with(1, "Auto", doorbell=True)


def test_read_setting_reflection_fallback_uses_bare_getter() -> None:
    host = MagicMock(spec=["set_custom_thing", "custom_thing"])
    host.custom_thing.return_value = 42

    assert read_setting(host, 0, "custom_thing") == 42

    host.custom_thing.assert_called_once_with(0)


async def test_apply_setting_reflection_fallback_uses_set_prefixed_method() -> None:
    host = MagicMock(spec=["set_custom_thing"])
    host.set_custom_thing = AsyncMock()

    await apply_setting(host, 0, "custom_thing", "value")

    host.set_custom_thing.assert_awaited_once_with(0, "value")


def test_read_setting_reflection_fallback_without_getter_raises() -> None:
    """A setter-only fallback (e.g. a write-only action like `siren`) must
    still work for apply_setting, but reading it must fail loudly instead of
    fabricating a None value."""
    host = MagicMock(spec=["set_custom_thing"])

    with pytest.raises(UnsupportedSettingError):
        read_setting(host, 0, "custom_thing")


def test_read_setting_unknown_key_raises_unsupported() -> None:
    host = MagicMock(spec=[])

    with pytest.raises(UnsupportedSettingError):
        read_setting(host, 0, "totally_unknown")


async def test_apply_setting_unknown_key_raises_unsupported() -> None:
    host = MagicMock(spec=[])

    with pytest.raises(UnsupportedSettingError):
        await apply_setting(host, 0, "totally_unknown", "value")


async def test_apply_setting_wraps_reolink_error() -> None:
    host = MagicMock()
    host.set_status_led = AsyncMock(side_effect=NotSupportedError("nope"))

    with pytest.raises(UnsupportedSettingError):
        await apply_setting(host, 0, "status_led", True)


def test_read_setting_wraps_reolink_error() -> None:
    host = MagicMock()
    host.status_led_enabled.side_effect = NotSupportedError("nope")

    with pytest.raises(UnsupportedSettingError):
        read_setting(host, 0, "status_led")


async def test_apply_setting_wraps_non_reolink_error() -> None:
    """Regression test: some reolink-aio setters/getters raise a raw KeyError
    or similar (not a ReolinkError) for firmware-specific response shapes
    their parsing code doesn't expect -- observed for push_enabled() on a
    real camera missing a 'scheduleEnable' field. That must still surface as
    a clear UnsupportedSettingError, not an unhandled traceback."""
    host = MagicMock()
    host.set_status_led = AsyncMock(side_effect=KeyError("scheduleEnable"))

    with pytest.raises(UnsupportedSettingError, match="KeyError"):
        await apply_setting(host, 0, "status_led", True)


def _value_passed_to_setter(await_args: object) -> object:
    """Extract the setting value from a mocked setter's recorded call,
    regardless of whether the setter takes it positionally (e.g.
    set_md_sensitivity(channel, value)) or as a keyword (e.g.
    set_volume(channel, volume=value))."""
    if await_args.kwargs:
        return next(iter(await_args.kwargs.values()))
    return await_args.args[-1]


@pytest.mark.parametrize(
    ("alias", "setter_attr"),
    [
        ("speaker_volume", "set_volume"),
        ("motion_sensitivity", "set_md_sensitivity"),
    ],
)
async def test_apply_setting_normalizes_whole_number_float_to_int(
    alias: str, setter_attr: str
) -> None:
    """Found on real hardware: Pulumi's dynamic-provider RPC layer
    serializes all numbers as protobuf doubles, so an int in cameras.yaml
    (e.g. speaker_volume: 90) arrives here as 90.0, which set_volume()
    rejects with "volume 90.0 not integer" since it strictly checks
    isinstance(value, int)."""
    host = MagicMock()
    setattr(host, setter_attr, AsyncMock())

    await apply_setting(host, 1, alias, 90.0)

    passed_value = _value_passed_to_setter(getattr(host, setter_attr).await_args)
    assert passed_value == 90
    assert isinstance(passed_value, int)


async def test_apply_setting_leaves_non_whole_float_unchanged() -> None:
    """None of our current settings are legitimately fractional, but the
    coercion must not corrupt a value that genuinely isn't a whole number."""
    host = MagicMock()
    host.set_volume = AsyncMock()

    await apply_setting(host, 1, "speaker_volume", 90.5)

    host.set_volume.assert_awaited_once_with(1, volume=90.5)


def test_read_setting_wraps_non_reolink_error() -> None:
    host = MagicMock()
    host.status_led_enabled.side_effect = KeyError("scheduleEnable")

    with pytest.raises(UnsupportedSettingError, match="KeyError"):
        read_setting(host, 0, "status_led")


def test_redact_secrets_masks_query_string_credentials() -> None:
    text = "GET http://cam/cgi-bin/api.cgi?cmd=Get&token=abc123&user=admin&Password=hunter2&pass=x&passwd=y"

    redacted = redact_secrets(text)

    for secret in ("abc123", "hunter2", "=x", "=y"):
        assert secret not in redacted
    assert "user=admin" in redacted
    assert "token=***" in redacted


def test_redact_secrets_masks_percent_encoded_values_in_full() -> None:
    # %26 and %20 are not delimiters, so no tail of the value may survive.
    text = "http://cam/?password=ab%26cd%20ef&user=admin"

    assert redact_secrets(text) == "http://cam/?password=***&user=admin"


def test_read_setting_redacts_secrets_in_error() -> None:
    host = MagicMock()
    host.status_led_enabled.side_effect = RuntimeError("failed: http://cam/?token=abc123")

    with pytest.raises(UnsupportedSettingError) as exc_info:
        read_setting(host, 0, "status_led")

    assert "abc123" not in str(exc_info.value)


async def test_apply_setting_redacts_secrets_in_error() -> None:
    host = MagicMock()
    host.set_status_led = AsyncMock(
        side_effect=RuntimeError("failed: http://cam/?password=hunter2")
    )

    with pytest.raises(UnsupportedSettingError) as exc_info:
        await apply_setting(host, 0, "status_led", True)

    assert "hunter2" not in str(exc_info.value)


async def test_connect_redacts_secrets_in_error(monkeypatch: pytest.MonkeyPatch) -> None:
    host = MagicMock()
    host.login = AsyncMock(side_effect=RuntimeError("failed: http://cam/?password=hunter2"))
    host.logout = AsyncMock()
    monkeypatch.setattr(provider, "Host", MagicMock(return_value=host))

    with pytest.raises(provider.ConnectionFailedError) as exc_info:
        await provider._connect("cam", None, "admin", "hunter2")

    assert "during login" in str(exc_info.value)
    assert "hunter2" not in str(exc_info.value)
    assert exc_info.value.__cause__ is None


async def test_refresh_states_redacts_secrets_in_error() -> None:
    host = MagicMock()
    host.get_states = AsyncMock(side_effect=RuntimeError("failed: http://cam/?token=abc123"))

    with pytest.raises(provider.ConnectionFailedError) as exc_info:
        await provider._refresh_states(host)

    assert "during get_states" in str(exc_info.value)
    assert "abc123" not in str(exc_info.value)
    assert exc_info.value.__cause__ is None


@pytest.mark.parametrize(
    ("alias", "getter_attr", "sentinel", "real_value"),
    [
        ("motion_sensitivity", "md_sensitivity", 0, 25),
        ("hdr", "HDR_state", -1, 2),
        ("daynight_mode", "daynight_state", None, "Auto"),
        ("daynight_threshold", "daynight_threshold", None, 50),
        ("backlight_mode", "backlight_state", None, "Off"),
        ("post_recording_time", "post_recording_time", "", "15 Seconds"),
        ("spotlight_mode", "whiteled_mode", None, 1),
        ("spotlight_brightness", "whiteled_brightness", None, 80),
        ("auto_track_disappear_time", "auto_track_disappear_time", -1, 10),
        ("auto_track_stop_time", "auto_track_stop_time", -1, 20),
    ],
)
def test_read_setting_treats_getter_sentinel_as_unsupported(
    alias: str, getter_attr: str, sentinel: object, real_value: object
) -> None:
    """Found on real hardware: HDR_state() returned -1, later rejected by
    set_HDR()'s validation on `pulumi up`."""
    host = MagicMock()
    getattr(host, getter_attr).return_value = sentinel

    with pytest.raises(UnsupportedSettingError):
        read_setting(host, 0, alias)

    # A real, in-range value must still pass through untouched.
    getattr(host, getter_attr).return_value = real_value
    assert read_setting(host, 0, alias) == real_value


@pytest.mark.parametrize(
    ("alias", "ai_type"),
    [
        ("ai_animal_sensitivity", "dog_cat"),
        ("ai_person_sensitivity", "people"),
        ("baby_cry_sensitivity", "cry"),
        ("ai_vehicle_sensitivity", "vehicle"),
        ("ai_package_sensitivity", "package"),
    ],
)
def test_read_setting_ai_sensitivity_calls_getter_with_ai_type(alias: str, ai_type: str) -> None:
    host = MagicMock()
    host.ai_sensitivity.return_value = 42

    assert read_setting(host, 3, alias) == 42

    host.ai_sensitivity.assert_called_once_with(3, ai_type)


@pytest.mark.parametrize(
    ("alias", "ai_type"),
    [
        ("ai_animal_sensitivity", "dog_cat"),
        ("ai_person_sensitivity", "people"),
        ("baby_cry_sensitivity", "cry"),
        ("ai_vehicle_sensitivity", "vehicle"),
        ("ai_package_sensitivity", "package"),
    ],
)
def test_read_setting_ai_sensitivity_treats_zero_as_unsupported(alias: str, ai_type: str) -> None:
    """ai_sensitivity() returns 0 -- a legitimate in-range value, not a
    dedicated sentinel -- when the channel hasn't reported that ai_type's
    settings yet, the same ambiguity motion_sensitivity already guards
    against."""
    host = MagicMock()
    host.ai_sensitivity.return_value = 0

    with pytest.raises(UnsupportedSettingError):
        read_setting(host, 0, alias)


@pytest.mark.parametrize(
    ("alias", "ai_type"),
    [
        ("ai_person_delay", "people"),
        ("ai_vehicle_delay", "vehicle"),
        ("ai_animal_delay", "dog_cat"),
    ],
)
def test_read_setting_ai_delay_calls_getter_with_ai_type(alias: str, ai_type: str) -> None:
    host = MagicMock()
    host.supported.return_value = True
    host._ai_alarm_settings = {3: {ai_type: {"stay_time": 4}}}
    host.ai_delay.return_value = 4

    assert read_setting(host, 3, alias) == 4

    host.ai_delay.assert_called_once_with(3, ai_type)


@pytest.mark.parametrize(
    ("alias", "ai_type"),
    [
        ("ai_person_delay", "people"),
        ("ai_vehicle_delay", "vehicle"),
        ("ai_animal_delay", "dog_cat"),
    ],
)
def test_read_setting_ai_delay_raises_when_ai_type_not_supported(alias: str, ai_type: str) -> None:
    host = MagicMock()
    host.supported.side_effect = lambda _channel, cap: cap == "ai_delay"

    with pytest.raises(UnsupportedSettingError, match=f"AI '{ai_type}' is not supported"):
        read_setting(host, 0, alias)


@pytest.mark.parametrize(
    ("alias", "ai_type"),
    [
        ("ai_person_delay", "people"),
        ("ai_vehicle_delay", "vehicle"),
        ("ai_animal_delay", "dog_cat"),
    ],
)
def test_read_setting_ai_delay_raises_when_unreported(alias: str, ai_type: str) -> None:
    host = MagicMock()
    host.supported.return_value = True
    host._ai_alarm_settings = {}

    with pytest.raises(UnsupportedSettingError, match="has not been reported"):
        read_setting(host, 0, alias)


def test_read_setting_privacy_mode_calls_baichuan_getter() -> None:
    host = MagicMock()
    host.baichuan.privacy_mode.return_value = True

    assert read_setting(host, 3, "privacy_mode") is True

    host.baichuan.privacy_mode.assert_called_once_with(3)


def test_read_setting_privacy_mode_treats_none_as_unsupported() -> None:
    host = MagicMock()
    host.baichuan.privacy_mode.return_value = None

    with pytest.raises(UnsupportedSettingError):
        read_setting(host, 0, "privacy_mode")


@pytest.mark.parametrize(
    ("alias", "getter_attr"),
    [
        ("auto_tracking", "auto_track_enabled"),
        ("guard_return_time", "ptz_guard_time"),
        ("siren_on_event", "audio_alarm_enabled"),
    ],
)
def test_read_setting_new_alias_calls_getter(alias: str, getter_attr: str) -> None:
    host = MagicMock()
    getattr(host, getter_attr).return_value = "sentinel"

    assert read_setting(host, 3, alias) == "sentinel"

    getattr(host, getter_attr).assert_called_once_with(3)


def test_read_setting_does_not_double_wrap_unsupported_setting_error() -> None:
    host = MagicMock()
    host.HDR_state.return_value = -1

    with pytest.raises(UnsupportedSettingError) as exc_info:
        read_setting(host, 0, "hdr")

    assert "Could not read setting" not in str(exc_info.value)
