import os, sys, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import ted5000_config as t


class Fake(BaseHTTPRequestHandler):
    token = 1000
    log = []
    def log_message(self, *a): pass
    def do_GET(self):
        u = urlparse(self.path)
        if u.path.endswith("setUtilityData.cgi"):
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            Fake.log.append(q)
            ok = q["U"] == str(Fake.token) or len(Fake.log) == 1
            Fake.token += 1
            self.send_response(200)
            self.send_header("Page-Id", f"syset={Fake.token}")
            self.end_headers()
            self.wfile.write(b"ok" if ok else b"ignored")
        else:
            self.send_response(200); self.end_headers()
            self.wfile.write(b"<UtilitySettings><MeterReadDate>5</MeterReadDate><PlanType>0</PlanType>"
                b"<EnergyRates><Season1><Step1><TOU1>19595</TOU1></Step1></Season1></EnergyRates>"
                b"<AdditionalCharges><Season1><Tax>300</Tax><FixedCharge>1500</FixedCharge></Season1></AdditionalCharges></UtilitySettings>")


class Tests(unittest.TestCase):
    def test_build_commands_units(self):
        c = t.build_commands(0.19595, 3.0, 15.0, 3, 42)
        self.assertIn("FIELD=ER&SEASON=0&TIER=0&T1=19595&T2=0&T3=0&T4=0", c)
        self.assertIn("FIELD=TAX&VALUE=300&SEASON=0", c)
        self.assertIn("FIELD=FIXEDCHARGE&VALUE=1500&SEASON=0", c)
        self.assertIn("FIELD=MRD&VALUE=3", c)
        self.assertEqual(c[-1], "FIELD=STOREUTIL&VALUE=saved")

    def test_no_mrd_when_omitted(self):
        self.assertFalse(any("MRD" in q for q in t.build_commands(.1, 0, 0, None, 1)))

    def test_token_chaining_and_read(self):
        srv = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        host = f"127.0.0.1:{srv.server_port}"
        Fake.token, Fake.log = 1000, []
        res = list(t.apply_commands(host, t.build_commands(.1, 0, 0, None, 1), 1000))
        self.assertEqual({b for _, b, _ in res[1:]}, {"ok"})
        self.assertEqual(t.read_settings(host)["rate_raw"], "19595")
        srv.shutdown()


if __name__ == "__main__":
    unittest.main()
