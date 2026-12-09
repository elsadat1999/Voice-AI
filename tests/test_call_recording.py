"""Call recording: a snoop channel on the caller records the conversation."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from src.engine import Engine


def _engine():
    engine = Engine.__new__(Engine)
    engine.ari_client = SimpleNamespace(
        send_command=AsyncMock(return_value={"id": "snoop-1"}),
        record_channel=AsyncMock(return_value=True),
        hangup_channel=AsyncMock(return_value=True),
    )
    engine.config = SimpleNamespace(asterisk=SimpleNamespace(app_name="asterisk-ai-voice-agent"))
    engine._seen_aux_channels = set()
    return engine


def test_recording_name_matches_customer_panel():
    assert Engine.call_recording_name("1795429889.5793") == "ava-call-1795429889-5793"


@pytest.mark.asyncio
async def test_recording_is_off_unless_enabled(monkeypatch):
    monkeypatch.delenv("CALL_RECORDING_ENABLED", raising=False)
    engine = _engine()
    await engine._start_call_recording("1795429889.5793")
    engine.ari_client.send_command.assert_not_called()


@pytest.mark.asyncio
async def test_enabled_recording_snoops_both_directions(monkeypatch):
    monkeypatch.setenv("CALL_RECORDING_ENABLED", "true")
    engine = _engine()
    await engine._start_call_recording("1795429889.5793")
    engine.ari_client.send_command.assert_awaited_once_with(
        "POST",
        "channels/1795429889.5793/snoop",
        params={
            "spy": "both",
            "whisper": "none",
            "app": "asterisk-ai-voice-agent",
            "appArgs": "call-recording,1795429889.5793",
        },
    )


@pytest.mark.asyncio
async def test_snoop_failure_never_raises(monkeypatch):
    monkeypatch.setenv("CALL_RECORDING_ENABLED", "true")
    engine = _engine()
    engine.ari_client.send_command.side_effect = RuntimeError("ARI down")
    await engine._start_call_recording("1795429889.5793")


@pytest.mark.asyncio
async def test_recording_channel_records_under_the_call_name():
    engine = _engine()
    await engine._handle_call_recording_channel("snoop-1", ["call-recording", "1795429889.5793"])
    assert "snoop-1" in engine._seen_aux_channels
    engine.ari_client.record_channel.assert_awaited_once_with(
        "snoop-1",
        name="ava-call-1795429889-5793",
        format="wav",
        if_exists="overwrite",
        max_duration_seconds=900,
    )
    engine.ari_client.hangup_channel.assert_not_called()


@pytest.mark.asyncio
async def test_recording_channel_hangs_up_when_record_fails():
    engine = _engine()
    engine.ari_client.record_channel.return_value = False
    await engine._handle_call_recording_channel("snoop-1", ["call-recording", "1795429889.5793"])
    engine.ari_client.hangup_channel.assert_awaited_once_with("snoop-1")
