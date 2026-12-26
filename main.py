from datetime import datetime
import json
import os
import ssl
import sys
import threading
import time
import paho.mqtt.client as mqtt
import webview

APP_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
BUNDLE_DIR = getattr(sys, "_MEIPASS", APP_DIR)
DATA_FILE = os.path.join(APP_DIR, "data.json")
HTML_FILE = os.path.join(BUNDLE_DIR, "index.html")

class SpoolsApp:
    def __init__(self):
        self.lock = threading.Lock()
        self.state = {}
        self.watchers = {}
        self.logs = []

    def add_log(self, ip, kind, text):
        ts = datetime.now().strftime("%H:%M:%S")
        entry = {"ts": ts, "ip": ip, "kind": kind, "text": text}
        with self.lock:
            self.logs.append(entry)
            if len(self.logs) > 250:
                self.logs = self.logs[-250:]

    def get_mqtt_logs(self):
        with self.lock:
            return list(self.logs)

    def clear_mqtt_logs(self):
        with self.lock:
            self.logs.clear()
        return True

    def load_vault(self):
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    return f.read()
            except Exception:
                return ""
        return ""

    def save_vault(self, json_str):
        try:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                f.write(json_str)
            if json_str.strip():
                data = json.loads(json_str)
                if isinstance(data, dict) and "printers" in data:
                    self.sync_printers(data["printers"])
            else:
                self.sync_printers([])
            return True
        except Exception as e:
            self.add_log("SYSTEM", "ERR", f"Save error: {e}")
            return False

    def get_bambu_status(self):
        with self.lock:
            return json.loads(json.dumps(self.state))

    def sync_printers(self, printers):
        desired = {}
        for p in printers:
            ip = (p.get("ip") or "").strip()
            sn = (p.get("sn") or "").strip()
            code = (p.get("code") or "").strip()
            if ip and sn and code:
                desired[ip] = (sn, code)

        for ip in list(self.watchers.keys()):
            if ip not in desired or self.watchers[ip]["sig"] != desired[ip]:
                self.watchers[ip]["stop"].set()
                del self.watchers[ip]
                with self.lock:
                    self.state.pop(ip, None)
                self.add_log(ip, "SYS", "Stopped MQTT watcher")

        for ip, (sn, code) in desired.items():
            if ip not in self.watchers:
                stop_ev = threading.Event()
                t = threading.Thread(
                    target=self._watch_printer,
                    args=(ip, sn, code, stop_ev),
                    daemon=True,
                )
                self.watchers[ip] = {"thread": t, "stop": stop_ev, "sig": (sn, code)}
                t.start()

    @staticmethod
    def _decode_tray_id(val):
        try:
            v = int(val)
            if 0 <= v < 16:
                return v
            if v > 255:
                lo = v & 0xFF
                hi = (v >> 8) & 0xFF
                if 0 <= lo < 16:
                    return lo
                if 0 <= hi < 16:
                    return hi
        except Exception:
            pass
        return -1
    def _watch_printer(self, ip, sn, code, stop_ev):
        self.add_log(ip, "SYS", f"Starting MQTT watcher (SN: {sn})")
        job_tracker = {"start_ts": None, "last_rem": 0}
        with self.lock:
            self.state.setdefault(ip, {
                "online": False,
                "nozzle_map": {},
                "head_nozzle": None,
                "rack_nozzles": [],
                "nozzles": [],
                "nozzle": 0,
                "nozzle_target": 0,
                "bed": 0,
                "bed_target": 0,
                "percent": 0,
                "remaining": 0,
                "added_hours": 0.0,
                "state": "IDLE",
                "active_slot": -1,
                "slots": [],
            })

        def on_connect(client, userdata, flags, rc, props=None):
            if rc == 0:
                with self.lock:
                    self.state[ip]["online"] = True
                self.add_log(ip, "CONN", f"Connected (rc=0) -> Subscribed device/{sn}/report")
                client.subscribe(f"device/{sn}/report")
                client.publish(
                    f"device/{sn}/request",
                    json.dumps({"pushing": {"sequence_id": "0", "command": "pushall"}}),
                )
                self.add_log(ip, "TX", "Sent pushall command")
            else:
                self.add_log(ip, "ERR", f"Connection refused (rc={rc})")

        def on_disconnect(client, userdata, flags, rc, props=None):
            with self.lock:
                if ip in self.state:
                    self.state[ip]["online"] = False
                    self.state[ip]["active_slot"] = -1
                    self.state[ip]["slots"] = []
                    self.state[ip]["nozzle_map"] = {}
                    self.state[ip]["head_nozzle"] = None
                    self.state[ip]["rack_nozzles"] = []
                    self.state[ip]["nozzles"] = []
            self.add_log(ip, "DISC", f"Disconnected (rc={rc})")

        def on_message(client, userdata, msg):
            raw_txt = msg.payload.decode("utf-8", errors="ignore")
            try:
                payload = json.loads(raw_txt)
                p = payload.get("print")
                if not isinstance(p, dict):
                    self.add_log(ip, "RX", raw_txt[:350])
                    return

                summary = []
                if "gcode_state" in p:
                    summary.append(f"state={p['gcode_state']}")
                if "mc_percent" in p:
                    summary.append(f"pct={p['mc_percent']}%")
                if "nozzle_temper" in p:
                    summary.append(f"nz={p['nozzle_temper']}°")
                if "bed_temper" in p:
                    summary.append(f"bed={p['bed_temper']}°")
                if "tray_now" in p:
                    summary.append(f"tray_now={p['tray_now']}")
                if isinstance(p.get("ams"), dict):
                    ams_d = p["ams"]
                    if "tray_now" in ams_d:
                        summary.append(f"ams.tray_now={ams_d['tray_now']}")
                    if "tray_tar" in ams_d:
                        summary.append(f"ams.tray_tar={ams_d['tray_tar']}")
                    if isinstance(ams_d.get("ams"), list):
                        summary.append(f"ams_units={len(ams_d['ams'])}")
                if isinstance(p.get("device"), dict):
                    summary.append(f"device_raw={json.dumps(p['device'])}")

                log_line = " | ".join(summary) if summary else raw_txt[:300]
                self.add_log(ip, "RX", log_line)

                with self.lock:
                    st = self.state.setdefault(ip, {
                        "slots": [],
                        "nozzles": [],
                        "nozzle_map": {},
                        "head_nozzle": None,
                        "rack_nozzles": [],
                        "added_hours": 0.0,
                    })
                    st["online"] = True
                    if "nozzle_temper" in p:
                        st["nozzle"] = round(float(p["nozzle_temper"]))
                    if "nozzle_target_temper" in p:
                        st["nozzle_target"] = round(float(p["nozzle_target_temper"]))

                    if "tray_now" in p:
                        st["active_slot"] = self._decode_tray_id(p["tray_now"])

                    ams_block = p.get("ams")
                    if isinstance(ams_block, dict):
                        if "tray_now" in ams_block:
                            st["active_slot"] = self._decode_tray_id(ams_block["tray_now"])
                        elif "tray_tar" in ams_block and st.get("active_slot", -1) < 0:
                            st["active_slot"] = self._decode_tray_id(ams_block["tray_tar"])

                    dev = p.get("device")
                    if isinstance(dev, dict):
                        nz_map = st.setdefault("nozzle_map", {})
                        for sub_key in ("nozzle", "extruder", "tool"):
                            sub_obj = dev.get(sub_key)
                            if not isinstance(sub_obj, dict):
                                continue
                            info_list = sub_obj.get("info")
                            if not isinstance(info_list, list):
                                continue
                            for info in info_list:
                                idx_id = int(info.get("id", -1))
                                if "tray_now" in info:
                                    tid = self._decode_tray_id(info["tray_now"])
                                    if tid >= 0:
                                        st["active_slot"] = tid
                                raw_t = info.get("temp")
                                if raw_t is not None:
                                    t_int = int(raw_t)
                                    cur_t = round(t_int & 0xFFFF) if t_int > 1000 else round(float(raw_t))
                                    tar_t = round((t_int >> 16) & 0xFFFF) if t_int > 1000 else 0
                                    if "tar" in info:
                                        tar_t = round(float(info["tar"]))
                                    if idx_id == 0:
                                        st["head_nozzle"] = {"cur": cur_t, "tar": tar_t}
                                    elif idx_id > 0:
                                        nz_map[idx_id] = {"cur": cur_t, "tar": tar_t}

                        if nz_map:
                            keys = sorted(nz_map.keys())
                            st["rack_nozzles"] = [nz_map[k] for k in keys]

                    if "bed_temper" in p:
                        st["bed"] = round(float(p["bed_temper"]))
                    if "bed_target_temper" in p:
                        st["bed_target"] = round(float(p["bed_target_temper"]))
                    if "mc_percent" in p:
                        st["percent"] = int(p["mc_percent"])
                    if "mc_remaining_time" in p:
                        rem_m = int(p["mc_remaining_time"])
                        st["remaining"] = rem_m
                        if rem_m > job_tracker["last_rem"]:
                            job_tracker["last_rem"] = rem_m

                    if "gcode_state" in p:
                        new_state = str(p["gcode_state"]).upper()
                        old_state = str(st.get("state", "IDLE")).upper()
                        st["state"] = new_state
                        if new_state == "RUNNING" and old_state != "RUNNING":
                            job_tracker["start_ts"] = time.time()
                            job_tracker["last_rem"] = st.get("remaining", 0)
                        elif new_state == "FINISH" and old_state == "RUNNING":
                            elapsed_hrs = 0.0
                            if job_tracker["start_ts"]:
                                elapsed_hrs = (time.time() - job_tracker["start_ts"]) / 3600.0
                            elif job_tracker["last_rem"] > 0:
                                elapsed_hrs = job_tracker["last_rem"] / 60.0
                            if elapsed_hrs > 0:
                                st["added_hours"] = round(st.get("added_hours", 0.0) + elapsed_hrs, 2)
                                self.add_log(ip, "SYS", f"Job finished: +{elapsed_hrs:.2f}h added")
                            job_tracker["start_ts"] = None
                            job_tracker["last_rem"] = 0

                    if isinstance(ams_block, dict) and isinstance(ams_block.get("ams"), list):
                        trays_out = []
                        for unit in sorted(ams_block["ams"], key=lambda u: int(u.get("id", 0))):
                            raw_trays = unit.get("tray", [])
                            trays = {int(t.get("id", 0)): t for t in raw_trays}
                            slot_count = max(4, len(raw_trays), (max(trays.keys()) + 1) if trays else 4)
                            for idx in range(slot_count):
                                tr = trays.get(idx)
                                if tr and tr.get("tray_type"):
                                    raw_col = str(tr.get("tray_color", ""))
                                    hex_col = f"#{raw_col[:6].upper()}" if len(raw_col) >= 6 else "#CBD5E1"
                                    trays_out.append({
                                        "mat": tr.get("tray_type", ""),
                                        "sub": tr.get("tray_sub_brands", "") or tr.get("tray_type", ""),
                                        "color": hex_col,
                                        "remain": int(tr.get("remain", -1)),
                                    })
                                else:
                                    trays_out.append({"mat": "", "sub": "", "color": "", "remain": -1})
                        st["slots"] = trays_out
            except Exception as e:
                self.add_log(ip, "ERR", f"Parse error: {e}")

        while not stop_ev.is_set():
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
            client.username_pw_set("bblp", code)
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            client.tls_set_context(ctx)
            client.on_connect = on_connect
            client.on_disconnect = on_disconnect
            client.on_message = on_message
            try:
                self.add_log(ip, "SYS", "Connecting to port 8883...")
                client.connect(ip, 8883, keepalive=30)
                client.loop_start()
                while not stop_ev.is_set():
                    time.sleep(1)
                client.loop_stop()
                client.disconnect()
            except Exception as e:
                self.add_log(ip, "ERR", f"Offline / Connect failed: {e}")
                with self.lock:
                    if ip in self.state:
                        self.state[ip]["online"] = False
                        self.state[ip]["active_slot"] = -1
                        self.state[ip]["slots"] = []
                        self.state[ip]["nozzle_map"] = {}
                        self.state[ip]["head_nozzle"] = None
                        self.state[ip]["rack_nozzles"] = []
                        self.state[ip]["nozzles"] = []
                stop_ev.wait(8)

if __name__ == "__main__":
    api = SpoolsApp()
    window = webview.create_window(
        "Spools.txt — v.0.1.0",
        url=HTML_FILE,
        js_api=api,
        width=1720,
        height=1020,
        min_size=(1720, 840),
    )
    webview.start(http_server=True)
