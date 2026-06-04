"""Offline unit tests — no device or network required."""

import hashlib
import hmac
import xml.etree.ElementTree as ET

import pytest

from dspw215 import DSPW215
from dspw215.client import _hmac_md5
from dspw215.mqtt_bridge import BridgeConfig, _slug


def _ref(key: str, msg: str) -> str:
    return hmac.new(key.encode(), msg.encode(), hashlib.md5).hexdigest().upper()


def test_hmac_md5_is_uppercase_hex():
    out = _hmac_md5("key", "msg")
    assert out == _ref("key", "msg")
    assert out == out.upper()
    assert len(out) == 32


def test_auth_key_derivation_composition():
    # Guards the field order: key = PublicKey + PIN, msg = Challenge.
    public_key, pin, challenge = "PUBLICKEY", "123456", "CHALLENGE123"
    private = _hmac_md5(public_key + pin, challenge)
    login = _hmac_md5(private, challenge)
    assert private == _ref("PUBLICKEY123456", "CHALLENGE123")
    assert login == _ref(private, "CHALLENGE123")


def test_envelope_structure():
    env = DSPW215._envelope("GetSocketSettings", "<ModuleID>1</ModuleID>")
    assert env.startswith("<?xml")
    assert 'xmlns="http://purenetworks.com/HNAP1/"' in env
    assert "<GetSocketSettings " in env and "</GetSocketSettings>" in env
    # well-formed
    ET.fromstring(env.split("?>", 1)[1])


def test_auth_header_format():
    plug = DSPW215("1.2.3.4", "123456")
    plug._private_key = "DEADBEEF"
    plug._timestamp = "1700000000"
    header = plug._auth_header("GetSocketSettings")
    sig, ts = header.split(" ")
    assert ts == "1700000000"
    expected = _ref(
        "DEADBEEF",
        '1700000000"http://purenetworks.com/HNAP1/GetSocketSettings"',
    )
    assert sig == expected


def test_text_extraction_ignores_namespaces():
    xml = (
        '<soap:Envelope xmlns:soap="x"><soap:Body>'
        '<R xmlns="http://purenetworks.com/HNAP1/"><OPStatus>true</OPStatus></R>'
        "</soap:Body></soap:Envelope>"
    )
    root = ET.fromstring(xml)
    assert DSPW215._text(root, "OPStatus") == "true"
    assert DSPW215._text(root, "Missing") == ""


@pytest.mark.parametrize("bad", [("BOGUS-SEC", "AES"), ("WPA2-PSK", "BOGUS-ENC")])
def test_configure_wifi_validates_before_network(bad):
    plug = DSPW215("1.2.3.4", "123456")
    with pytest.raises(ValueError):
        plug.configure_wifi("ssid", "pw", security=bad[0], encryption=bad[1])


def test_slug():
    assert _slug("B0:C5:54:AB:CD:EF") == "b0_c5_54_ab_cd_ef"
    assert _slug("192.168.1.50") == "192_168_1_50"


def test_bridge_config_defaults():
    cfg = BridgeConfig(broker="b")
    assert cfg.discovery_prefix == "homeassistant"
    assert cfg.base_topic == "dspw215"
    assert cfg.poll_interval == 30.0
