from datetime import datetime
import json
import math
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
        self.lock = threading.RLock()
        self.watcher_lock = threading.RLock()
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
            data = json.loads(json_str) if json_str.strip() else {}

            if not isinstance(data, dict):
                raise ValueError("Configuration must be a JSON object")

            printers = data.get("printers", [])

            if not isinstance(printers, list):
                raise ValueError("'printers' must be a list")

            for printer in printers:
                if not isinstance(printer, dict):
                    raise ValueError("Invalid printer entry")

            temp_file = DATA_FILE + ".tmp"

            with open(temp_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

            os.replace(temp_file, DATA_FILE)

            self.sync_printers(printers)
            return True

        except Exception as e:
            self.add_log("SYSTEM", "ERR", f"Save error: {e}")
            return False

    def get_bambu_status(self):
        with self.lock:
            snapshot = json.loads(json.dumps(self.state))
            for ip, st in self.state.items():
                total_added = self.safe_number(st.get("added_hours"), 0.0)
                flushed = self.safe_number(st.get("flushed_hours"), 0.0)
                delta = round(max(0.0, total_added - flushed), 4)
                snapshot[ip]["added_hours"] = delta
                if delta > 0:
                    st["flushed_hours"] = round(flushed + delta, 4)
            return snapshot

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


    def refresh_printers(self):
        printers_cfg = []
        for ip, info in list(self.watchers.items()):
            sn, code = info["sig"]
            printers_cfg.append({"ip": ip, "sn": sn, "code": code})
            info["stop"].set()
            del self.watchers[ip]
            with self.lock:
                self.state.pop(ip, None)
            self.add_log(ip, "SYS", "Manual refresh: restarting MQTT watcher")

        if printers_cfg:
            self.sync_printers(printers_cfg)
        return True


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

    @staticmethod
    def safe_number(value, default=0, integer=False):
        try:
            number = float(value)

            if not math.isfinite(number):
                return default

            return round(number) if integer else number

        except (ValueError, TypeError, OverflowError):
            return default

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

        while not stop_ev.is_set():
            try:
                last_rx = time.time()
                last_push = 0.0
                conn_err = threading.Event()

                client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
                client.username_pw_set("bblp", code)
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                client.tls_set_context(ctx)
            except Exception as e:
                self.add_log(ip, "ERR", f"Init client failed: {e}")
                stop_ev.wait(5.0)
                continue

            def on_connect(client, userdata, flags, rc, props=None):
                nonlocal last_rx, last_push
                code_val = rc.value if hasattr(rc, "value") else rc
                if code_val == 0:
                    last_rx = time.time()
                    last_push = time.time()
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
                    conn_err.set()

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
                conn_err.set()
            
            def on_message(client, userdata, msg):
                nonlocal last_rx
                last_rx = time.time()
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
                        summary.append(f"progress={p['mc_percent']}%")
                    if "nozzle_temper" in p:
                        summary.append(f"nozzle={p['nozzle_temper']}°")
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
                            "flushed_hours": 0.0,
                        })
                        st["online"] = True
                        if "nozzle_temper" in p:
                            st["nozzle"] = self.safe_number(p["nozzle_temper"], st.get("nozzle", 0), integer=True)
                        if "nozzle_target_temper" in p:
                            st["nozzle_target"] = self.safe_number(p["nozzle_target_temper"], st.get("nozzle_target", 0), integer=True)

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
                            nozzle_obj = dev.get("nozzle")
                            if isinstance(nozzle_obj, dict) and isinstance(nozzle_obj.get("info"), list):
                                valid_items = []
                                for info in nozzle_obj["info"]:
                                    idx_id = self.safe_number(info.get("id"), -1, integer=True)
                                    if "tray_now" in info:
                                        tid = self._decode_tray_id(info["tray_now"])
                                        if tid >= 0:
                                            st["active_slot"] = tid
                                    raw_t = info.get("temp")
                                    if raw_t is not None and idx_id >= 0:
                                        t_int = self.safe_number(raw_t, -1, integer=True)
                                        if t_int < 0 or t_int == 0xFFFF or t_int == 0xFFFFFFFF:
                                            continue
                                        cur_t = round(t_int & 0xFFFF) if t_int > 1000 else self.safe_number(raw_t, 0, integer=True)
                                        tar_t = round((t_int >> 16) & 0xFFFF) if t_int > 1000 else 0
                                        if "tar" in info:
                                            tar_t = self.safe_number(info["tar"], tar_t, integer=True)
                                        valid_items.append((idx_id, {"id": idx_id, "cur": cur_t, "tar": tar_t}))

                                if len(valid_items) > 1:
                                    nz_map.clear()
                                    for k, v in valid_items:
                                        nz_map[k] = v
                                elif len(valid_items) == 1:
                                    k, v = valid_items[0]
                                    if not nz_map or k in nz_map:
                                        nz_map[k] = v

                            for sub_key in ("extruder", "tool"):
                                sub_obj = dev.get(sub_key)
                                if isinstance(sub_obj, dict) and isinstance(sub_obj.get("info"), list):
                                    for info in sub_obj["info"]:
                                        if "tray_now" in info:
                                            tid = self._decode_tray_id(info["tray_now"])
                                            if tid >= 0:
                                                st["active_slot"] = tid

                            if nz_map:
                                keys = sorted(nz_map.keys())
                                head_id = 0 if 0 in nz_map else keys[0]
                                st["head_nozzle"] = {"cur": nz_map[head_id]["cur"], "tar": nz_map[head_id]["tar"]}
                                st["rack_nozzles"] = [nz_map[k] for k in keys if k != head_id]
                        if "bed_temper" in p:
                            st["bed"] = self.safe_number(p["bed_temper"], st.get("bed", 0), integer=True)
                        if "bed_target_temper" in p:
                            st["bed_target"] = self.safe_number(p["bed_target_temper"], st.get("bed_target", 0), integer=True)
                        if "mc_percent" in p:
                            st["percent"] = self.safe_number(p["mc_percent"], st.get("percent", 0), integer=True)
                        if "mc_remaining_time" in p:
                            rem_m = self.safe_number(p["mc_remaining_time"], 0, integer=True)
                            st["remaining"] = rem_m
                            if rem_m > self.safe_number(job_tracker.get("last_rem"), 0, integer=True):
                                job_tracker["last_rem"] = rem_m

                        if "gcode_state" in p:
                            new_state = str(p["gcode_state"] or "IDLE").upper()
                            old_state = str(st.get("state", "IDLE")).upper()
                            st["state"] = new_state
                            if new_state == "RUNNING" and not job_tracker.get("start_ts"):
                                job_tracker["start_ts"] = time.time()
                                job_tracker["last_rem"] = self.safe_number(st.get("remaining"), 0, integer=True)
                            elif new_state == "FINISH" and old_state in ("RUNNING", "PAUSE"):
                                elapsed_hrs = 0.0
                                start_ts = job_tracker.get("start_ts")
                                last_rem = self.safe_number(job_tracker.get("last_rem"), 0, integer=True)
                                if isinstance(start_ts, (int, float)) and start_ts > 0:
                                    elapsed_hrs = max(0.0, (time.time() - start_ts) / 3600.0)
                                elif last_rem > 0:
                                    elapsed_hrs = last_rem / 60.0
                                if elapsed_hrs > 0:
                                    cur_added = self.safe_number(st.get("added_hours"), 0.0)
                                    st["added_hours"] = round(cur_added + elapsed_hrs, 4)
                                    self.add_log(ip, "SYS", f"Job finished: +{elapsed_hrs:.4f}h added")
                                job_tracker["start_ts"] = None
                                job_tracker["last_rem"] = 0
                            elif new_state in ("IDLE", "FAILED"):
                                job_tracker["start_ts"] = None
                                job_tracker["last_rem"] = 0


                        if isinstance(ams_block, dict) and isinstance(ams_block.get("ams"), list):
                            trays_out = []
                            for unit in sorted(ams_block["ams"], key=lambda u: self.safe_number(u.get("id"), 0, integer=True)):
                                raw_trays = unit.get("tray", [])
                                trays = {self.safe_number(t.get("id"), 0, integer=True): t for t in raw_trays}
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
                                            "remain": self.safe_number(tr.get("remain"), -1, integer=True),
                                        })
                                    else:
                                        trays_out.append({"mat": "", "sub": "", "color": "", "remain": -1})
                            st["slots"] = trays_out
                except Exception as e:
                    self.add_log(ip, "ERR", f"Parse error: {e}")




            client.on_connect = on_connect
            client.on_disconnect = on_disconnect
            client.on_message = on_message

            try:
                self.add_log(ip, "SYS", "Connecting to port 8883...")
                client.connect(ip, 8883, keepalive=15)
                client.loop_start()

                while not stop_ev.is_set() and not conn_err.is_set():
                    now = time.time()
                    with self.lock:
                        cur_state = str(self.state.get(ip, {}).get("state", "IDLE")).upper()

                    is_busy = cur_state in ("RUNNING", "PREPARE", "PAUSE")
                    push_interval = 30 if is_busy else 45
                    rx_timeout = 45 if is_busy else 95

                    if now - last_push >= push_interval:
                        try:
                            info_pub = client.publish(
                                f"device/{sn}/request",
                                json.dumps({"pushing": {"sequence_id": "0", "command": "pushall"}}),
                            )
                            if info_pub.rc != mqtt.MQTT_ERR_SUCCESS:
                                self.add_log(ip, "ERR", f"Publish failed rc={info_pub.rc} — reconnecting...")
                                conn_err.set()
                                break
                            last_push = now
                        except Exception as e:
                            self.add_log(ip, "ERR", f"Publish exception: {e}")
                            conn_err.set()
                            break

                    if now - last_rx > rx_timeout:
                        self.add_log(ip, "SYS", f"MQTT timeout ({rx_timeout}s no data) — reconnecting...")
                        with self.lock:
                            if ip in self.state:
                                self.state[ip]["online"] = False
                        break

                    stop_ev.wait(1.0)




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
            finally:
                try:
                    client.disconnect()
                except Exception:
                    pass
                try:
                    client.loop_stop()
                except Exception:
                    pass



            if not stop_ev.is_set():
                stop_ev.wait(4.0)


if __name__ == "__main__":
    api = SpoolsApp()
    window = webview.create_window(
        "Spools.txt — v.0.1.3",
        url=HTML_FILE,
        js_api=api,
        width=1720,
        height=1020,
        min_size=(1720, 840),
    )
    webview.start(http_server=True)
