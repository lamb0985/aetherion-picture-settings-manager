import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as manager

def sample():
    return {
        "original_context": {"source": 5},
        "profiles": {"1": {"format": "SDR 4K", "profiles": {"3": {
            "name": "Theater Day",
            "settings": {
                "source": {"value": 5}, "signal_dr_type": {"value": 1},
                "pic_mode": {"value": 3}, "color_temp": {"value": 2, "range": [0,0,0], "state": 1}
            },
            "indexed": {}
        }}}}
    }

class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.patch = patch.multiple(manager, CONFIG=self.dir, CATALOG=self.dir/"catalog.json")
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.addCleanup(self.temp.cleanup)
        auth=patch.object(manager,"AUTH",manager.load_auth({}))
        auth.start()
        self.addCleanup(auth.stop)
        self.client = manager.app.test_client()
        self.assertEqual(self.client.post("/api/login",json={"username":"admin","password":"admin"}).status_code,200)

    def test_empty_catalog(self):
        response = self.client.get("/api/catalog")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["summary"]["profiles"], 0)

    def test_import_and_summary(self):
        data = sample()
        data["adb_endpoint"] = "private"
        response = self.client.post("/api/catalog", json=data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["summary"]["profiles"], 1)
        self.assertEqual(response.json["summary"]["source"], 5)
        result = self.client.get("/api/catalog").json
        self.assertNotIn("adb_endpoint", result)
        self.assertEqual(result["summary"]["general"], 4)

    def test_reject_mismatched_source(self):
        data = sample()
        data["profiles"]["1"]["profiles"]["3"]["settings"]["source"]["value"] = 9
        self.assertEqual(self.client.post("/api/catalog", json=data).status_code, 400)
        self.assertFalse(manager.CATALOG.exists())

    def test_reject_cross_site(self):
        self.assertEqual(self.client.post("/api/catalog", json=sample(),
            headers={"Sec-Fetch-Site":"cross-site"}).status_code, 403)

    def test_home(self):
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_connection_read_only(self):
        with patch.object(manager, "endpoint", return_value="192.0.2.1:12345"), \
             patch.object(manager, "adb", side_effect=["connected", "device\n"]) as adb, \
             patch.object(manager, "live_context", return_value={"source":5,"signal_dr_type":1,"pic_mode":3}):
            result = self.client.post("/api/connection", json={})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json["context"]["source"], 5)
            self.assertEqual(adb.call_count, 2)

    def test_disconnect_selected_projector(self):
        target="192.0.2.1:12345"
        with patch.object(manager,"endpoint",return_value=target), patch.object(manager.remote,"target",target), patch.object(manager.remote,"stop") as stop, patch.object(manager,"REMOTE_TOKEN","token"), patch.object(manager,"BULK_PLAN",{"token":"preview"}), patch.object(manager,"adb",side_effect=["disconnected","List of devices attached\n192.0.2.2:5555 device\n"]) as adb:
            result=self.client.post("/api/connection/disconnect",json={})
            self.assertEqual(result.status_code,200,result.json)
            stop.assert_called_once()
            self.assertEqual(adb.call_args_list[0].args,("disconnect",target))
            self.assertEqual(adb.call_args_list[1].args,("devices",))
            self.assertIsNone(manager.REMOTE_TOKEN)
            self.assertIsNone(manager.BULK_PLAN)

    def test_disconnect_busy(self):
        with manager.ADB_LOCK, patch.object(manager,"adb") as adb:
            result=self.client.post("/api/connection/disconnect",json={})
            self.assertEqual(result.status_code,409)
            adb.assert_not_called()

    def test_pair_new_projector(self):
        payload={"name":"New projector","host":"192.0.2.1","pairing_port":44444,"code":"012345"}
        with patch.object(manager.subprocess,"run",return_value=manager.subprocess.CompletedProcess([],0,"Successfully paired to 192.0.2.1:44444")) as run, patch.object(manager,"find_connection_port",return_value=(41367,"mDNS")), patch.object(manager.remote,"stop"):
            result=self.client.post("/api/connection/pair",json=payload)
        self.assertEqual(result.status_code,200,result.json)
        self.assertEqual(result.json["status"],"paired_saved")
        self.assertEqual(manager.devices.active_device(self.dir)["port"],41367)
        self.assertEqual(run.call_args.args[0],["adb","pair","192.0.2.1:44444"])
        self.assertEqual(run.call_args.kwargs["input"],"012345\n")
        self.assertNotIn("012345",str(result.json))

    def test_pair_failure_and_invalid_input(self):
        payload={"name":"New projector","host":"192.0.2.1","pairing_port":44444,"code":"012345"}
        with patch.object(manager.subprocess,"run",return_value=manager.subprocess.CompletedProcess([],1,"error: 012345")) as run:
            result=self.client.post("/api/connection/pair",json=payload)
            self.assertEqual(result.status_code,400)
            self.assertNotIn("012345",str(result.json))
            self.assertEqual(self.client.post("/api/connection/pair",json={**payload,"code":"bad"}).status_code,400)
            self.assertEqual(self.client.post("/api/connection/pair",json={**payload,"pairing_port":0}).status_code,400)
            self.assertEqual(run.call_count,1)
            self.assertIsNone(manager.devices.active_device(self.dir))

    def test_pair_discovery_failure_retains_authorization(self):
        payload={"name":"New projector","host":"192.0.2.1","pairing_port":44444,"code":"012345"}
        with patch.object(manager.subprocess,"run",return_value=manager.subprocess.CompletedProcess([],0,"Successfully paired to 192.0.2.1:44444")), patch.object(manager,"find_connection_port",side_effect=ValueError("No port")):
            result=self.client.post("/api/connection/pair",json=payload)
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json["status"],"paired")
        self.assertIsNone(manager.devices.active_device(self.dir))

    def test_pair_busy_and_cross_site(self):
        with patch.object(manager.subprocess,"run") as run:
            with manager.ADB_LOCK:
                self.assertEqual(self.client.post("/api/connection/pair",json={}).status_code,409)
            self.assertEqual(self.client.post("/api/connection/pair",json={},headers={"Sec-Fetch-Site":"cross-site"}).status_code,403)
            run.assert_not_called()

    def test_discover_wireless_port(self):
        records="List of discovered mdns services\nprojector _adb-tls-connect._tcp. 192.0.2.1:41367\npair _adb-tls-pairing._tcp. 192.0.2.1:44444\nother _adb-tls-connect._tcp. 192.0.2.2:55555\n"
        with patch.object(manager,"adb",return_value=records) as adb:
            self.assertEqual(manager.discover_adb_ports("192.0.2.1"),[41367])
            adb.assert_called_once_with("mdns","services")

    def test_discovery_preserves_saved_port(self):
        device={"id":"projector","host":"192.0.2.1","port":12345}
        with patch.object(manager.devices,"active_device",return_value=device), patch.object(manager,"discover_adb_ports",return_value=[41367]), patch.object(manager.devices,"save_device") as save:
            result=self.client.post("/api/connection/discover",json={"device":"projector"})
            self.assertEqual(result.status_code,200,result.json)
            self.assertEqual(result.json["port"],41367)
            save.assert_not_called()

    def test_discovery_tcp_fallback(self):
        device={"id":"projector","host":"192.0.2.1","port":12345}
        with patch.object(manager.devices,"active_device",return_value=device), patch.object(manager,"discover_adb_ports",return_value=[]), patch.object(manager.time,"sleep"), patch.object(manager,"scan_wireless_adb_ports",return_value=[41367]) as scan:
            result=self.client.post("/api/connection/discover",json={"device":"projector"})
            self.assertEqual(result.status_code,200,result.json)
            self.assertEqual(result.json["method"],"TCP")
            self.assertEqual(result.json["port"],41367)
            scan.assert_called_once_with("192.0.2.1")

    def test_wireless_protocol_probe(self):
        from unittest.mock import MagicMock
        cmd=int.from_bytes(b"STLS","little")
        header=struct.pack("<6I",cmd,0x01000000,0,0,0,cmd^0xffffffff)
        conn=MagicMock()
        conn.__enter__.return_value=conn
        conn.recv.side_effect=[header[:8],header[8:]]
        with patch.object(manager.socket,"create_connection",return_value=conn):
            self.assertTrue(manager.probe_wireless_adb("192.0.2.1",41367))
            self.assertEqual(conn.sendall.call_args.args[0][:4],b"CNXN")
        conn.recv.side_effect=[b"HTTP/1.1 200 OK\r\n\r\n",b""]
        with patch.object(manager.socket,"create_connection",return_value=conn):
            self.assertFalse(manager.probe_wireless_adb("192.0.2.1",41367))

    def test_scan_only_selected_ip(self):
        with patch.object(manager,"probe_wireless_adb",side_effect=lambda host,port: host=="192.0.2.1" and port==40001) as probe:
            self.assertEqual(manager.scan_wireless_adb_ports("192.0.2.1",40000,40002),[40001])
            self.assertEqual(probe.call_count,3)
            self.assertEqual({c.args for c in probe.call_args_list},{("192.0.2.1",p) for p in range(40000,40003)})

    def test_reboot_selected_device(self):
        device={"id":"projector","host":"192.0.2.1","port":41367}
        target="192.0.2.1:41367"
        with patch.object(manager.devices,"active_device",return_value=device), patch.object(manager.remote,"target",target), patch.object(manager.remote,"stop") as stop, patch.object(manager,"BULK_PLAN",{"token":"preview"}), patch.object(manager,"REMOTE_TOKEN","token"), patch.object(manager,"adb",side_effect=["device",""]) as adb:
            result=self.client.post("/api/connection/reboot",json={"device":"projector","confirm":True})
            self.assertEqual(result.status_code,200,result.json)
            self.assertEqual(result.json["status"],"reboot_requested")
            self.assertEqual(adb.call_args_list[-1].args,("-s",target,"reboot"))
            stop.assert_called_once()
            self.assertIsNone(manager.BULK_PLAN)

    def test_reboot_requires_confirmation_and_idle(self):
        device={"id":"projector","host":"192.0.2.1","port":41367}
        with patch.object(manager.devices,"active_device",return_value=device), patch.object(manager,"adb") as adb:
            self.assertEqual(self.client.post("/api/connection/reboot",json={"device":"projector"}).status_code,503)
            with manager.ADB_LOCK:
                self.assertEqual(self.client.post("/api/connection/reboot",json={"device":"projector","confirm":True}).status_code,409)
            adb.assert_not_called()

    def test_scan_without_import(self):
        device={"id":"projector","host":"192.0.2.1","port":41367}
        def run_worker(*args,**kwargs):
            from unittest.mock import Mock
            worker=Mock()
            worker.start.side_effect=kwargs["target"]
            return worker
        with patch.object(manager.devices,"active_device",return_value=device), patch.object(manager.devices,"snapshot",return_value={"profiles":{}}), patch.object(manager.remote,"running",return_value=False), patch.object(manager,"SCAN",dict(manager.SCAN)), patch.object(manager,"adb",side_effect=["connected","device"]), patch.object(manager.scanner,"scan",return_value=sample()) as scan, patch.object(manager.devices,"store") as store, patch.object(manager.threading,"Thread",side_effect=run_worker):
            result=self.client.post("/api/scan",json={})
            self.assertEqual(result.status_code,202,result.json)
            self.assertEqual(result.json["status"],"complete")
            self.assertEqual(scan.call_args.args[1],{"profiles":{}})
            store.assert_called_once()

class ParcelTests(unittest.TestCase):
    def test_decode(self):
        obj = {"msg": {"source": {"value":5}}}
        payload = json.dumps(obj).encode("utf-16le")
        raw = struct.pack("<ii", 0, len(payload)//2) + payload + b"\0\0"
        raw += b"\0" * (-len(raw)%4)
        words = [f"{w:08x}" for w, in struct.iter_unpack("<I", raw)]
        parcel = "Result: Parcel(\n" + "\n".join(
            "  0x%08x: %s  'ignored'" % (i*4, " ".join(words[i:i+4]))
            for i in range(0,len(words),4)) + "\n)"
        self.assertEqual(manager.decode_parcel(parcel), obj)

    def test_truncated(self):
        with self.assertRaises(ValueError):
            manager.decode_parcel("Result: Parcel(00000000 000000ff)")

if __name__ == "__main__":
    unittest.main()
