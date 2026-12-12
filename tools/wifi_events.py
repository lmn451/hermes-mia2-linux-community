"""Summarize one boot from journalctl JSON without emitting raw journal data."""
import json
import re
import sys


def summarize(lines):
    boot = None
    switches = []
    crashes = []
    previous = -1
    for line in lines:
        row = json.loads(line)
        if boot is None:
            boot = row["_BOOT_ID"]
        if row["_BOOT_ID"] != boot:
            raise ValueError("Select exactly one boot")
        ts = int(row["__MONOTONIC_TIMESTAMP"])
        if ts < previous:
            raise ValueError("Use chronological journal order")
        previous = ts
        msg = row.get("MESSAGE")
        if not isinstance(msg, str):
            continue
        if row.get("SYSLOG_IDENTIFIER") == "wpa_supplicant":
            if msg.startswith("wlan0: CTRL-EVENT-STARTED-CHANNEL-SWITCH"):
                match = re.search(r"\bfreq=(\d{4,5})\b", msg)
                switches.append((ts, int(match[1]) if match else None))
            elif msg.startswith("wlan0: CTRL-EVENT-CONNECTED") and crashes:
                last = crashes[-1]
                if last["reassociated_s"] is None:
                    last["reassociated_s"] = round((ts-last["at_us"])/1e6, 3)
        if row.get("_TRANSPORT") == "kernel" and "ath10k_snoc" in msg and "firmware crashed!" in msg:
            item = {"at_us": ts, "switch_delay_ms": None, "reassociated_s": None}
            if switches and ts-switches[-1][0] <= 1000000 and (
                    not crashes or switches[-1][0] > crashes[-1]["at_us"]):
                item["switch_delay_ms"] = round((ts-switches[-1][0])/1000, 1)
                item["target_MHz"] = switches[-1][1]
            crashes.append(item)
    if boot is None:
        raise ValueError("No readable journal entries")
    for item in crashes:
        del item["at_us"]
    return {"switches": len(switches), "crashes": crashes}


if __name__ == "__main__":
    try:
        print(json.dumps(summarize(sys.stdin), indent=2))
    except (ValueError, KeyError, TypeError, AttributeError):
        sys.exit("Expected chronological journalctl JSON from one boot")
