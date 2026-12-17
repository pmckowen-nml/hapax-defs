import json

import pytest
from fastapi.testclient import TestClient

from hapax_defs import cli, service
from hapax_defs.api import create_app
from hapax_defs.catalog import hapax_name
from hapax_defs.parser import parse


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app()) as c:
        yield c


def test_catalog_loaded_and_every_device_generates_a_valid_definition():
    cat = service.catalog()
    assert len(cat) >= 400
    bad = []
    for dev in cat.search(None, 100000):
        d = cat.definition(dev.id, outport="A", outchan=1)
        errs = [i for i in d.validate() if i.severity == "error"]
        if errs:
            bad.append((dev.id, errs[:2]))
        assert parse(d.emit())[0] == d
    assert bad == []


def test_hapax_name_sanitises():
    assert hapax_name("Filter Cutoff (Hz) / Res & Drive") == "Filter Cutoff Hz - Res +"
    assert hapax_name("***") == "PARAM"


def test_device_definition_credits_midi_guide():
    r = service.device_definition("sequential/prophet-6", outport="USBD2", outchan=3)
    assert r["valid"] and "OUTPORT USBD2" in r["text"] and "OUTCHAN 3" in r["text"]
    # the credit is sanitised to in-spec characters ("." is not in the template set)
    assert "midi guide CC-BY-SA-4 0" in r["text"] and r["filename"].endswith(".txt")


def test_rest_endpoints(client):
    assert client.get("/healthz").json()["status"] == "ok"
    body = client.get("/metrics").text
    assert 'hapax_defs_catalog_devices{source="midi.guide"}' in body
    devs = client.get("/v1/devices", params={"q": "prophet"}).json()["devices"]
    assert any(d["id"] == "sequential/prophet-6" for d in devs)
    r = client.get("/v1/devices/sequential/prophet-6/definition",
                   params={"outport": "A", "outchan": 1})
    assert r.status_code == 200 and r.json()["valid"]
    txt = client.get("/v1/devices/sequential/prophet-6/definition",
                     headers={"accept": "text/plain"})
    assert txt.text.startswith("#") and "attachment" in txt.headers["content-disposition"]
    v = client.post("/v1/validate", json={"text": "VERSION 1\nOUTCHAN 99\n"}).json()
    assert not v["valid"] and v["errors"][0]["line"] == 2
    parsed = client.post("/v1/parse", json={"text": "VERSION 1\n[CC]\n74 CUTOFF\n[/CC]\n"}).json()
    rendered = client.post("/v1/render", json={"definition": parsed["definition"]}).json()
    assert rendered["valid"] and "74 CUTOFF" in rendered["text"]
    lib = client.get("/v1/library", params={"q": "moog"}).json()
    assert lib["count"] >= 1
    one = client.get(f"/v1/library/{lib['definitions'][0]['id']}").json()
    assert "text" in one
    assert client.get("/v1/devices/nope/nope/definition").status_code == 404
    assert client.get("/v1/library/../../etc/passwd").status_code == 404
    assert client.post("/v1/render", json={"definition": {"bogus": 1}}).status_code == 422


def test_mcp_lists_and_calls_tools(client):
    headers = {"accept": "application/json, text/event-stream",
               "content-type": "application/json"}
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-03-26", "capabilities": {},
        "clientInfo": {"name": "test", "version": "0"}}}
    assert client.post("/mcp/", json=init, headers=headers).status_code == 200
    tools = client.post("/mcp/", headers=headers, json={
        "jsonrpc": "2.0", "id": 2, "method": "tools/list"}).json()["result"]["tools"]
    names = {t["name"] for t in tools}
    assert {"hapax_validate", "hapax_device_definition", "hapax_search_devices"} <= names
    call = client.post("/mcp/", headers=headers, json={
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "hapax_validate", "arguments": {"text": "VERSION 1\n"}}}).json()
    payload = json.loads(call["result"]["content"][0]["text"])
    assert payload["valid"] is True


def test_cli(tmp_path, capsys):
    out = tmp_path / "p6.txt"
    assert cli.main(["device", "sequential/prophet-6", "--outport", "A", "--outchan", "1",
                     "-o", str(out)]) == 0
    assert cli.main(["validate", str(out)]) == 0
    bad = tmp_path / "bad.txt"
    bad.write_text("VERSION 1\nOUTCHAN 0\n")
    assert cli.main(["validate", str(bad)]) == 1
    assert cli.main(["devices", "prophet"]) == 0
    assert "sequential/prophet-6" in capsys.readouterr().out
