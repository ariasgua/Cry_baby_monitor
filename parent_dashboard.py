#!/usr/bin/env python3
import json
import time
import csv
import os
import tkinter as tk

import paho.mqtt.client as mqtt

# --------- SETTINGS ---------
BROKER_HOST  = "172.20.10.3"   # <-- CHANGE TO YOUR PI IP
BROKER_PORT  = 1883
TOPIC_STATUS = "ariasgua/baby/cry_status"
TOPIC_ACK    = "ariasgua/baby/parent_ack"
ALERT_SECONDS = 5.0              # how long crying must last before alert
LOG_FILE      = "cry_log.csv"
# ----------------------------

state = {
    "crying": False,
    "last_update": None,
    "cry_start": None,
    "ack_required": False,
}

def ensure_log_file():
    if not os.path.exists(LOG_FILE):
        with open(LOG_FILE, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                "wall_time",
                "crying",
                "frame",
                "timestamp",
                "voice_ratio",
                "beep_ratio",
                "total_energy",
            ])

def log_event(msg):
    ensure_log_file()
    with open(LOG_FILE, "a", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            time.strftime("%Y-%m-%d %H:%M:%S"),
            msg.get("crying"),
            msg.get("frame"),
            msg.get("timestamp"),
            msg.get("voice_ratio"),
            msg.get("beep_ratio"),
            msg.get("total_energy"),
        ])

def update_ui():
    # Status label
    if state["crying"]:
        status_text = "BABY CRYING"
        status_color = "red"
    else:
        status_text = "Quiet"
        status_color = "green"

    status_label.config(text=status_text, bg=status_color)

    # Last update
    last = state["last_update"]
    if last is None:
        time_text = "Last update: (none)"
    else:
        time_text = "Last update: " + time.strftime(
            "%Y-%m-%d %H:%M:%S", time.localtime(last)
        )
    time_label.config(text=time_text)

    # Crying duration
    if state["cry_start"] is not None:
        dur = time.time() - state["cry_start"]
        duration_label.config(text=f"Crying duration: {dur:.1f} s")
    else:
        duration_label.config(text="Crying duration: 0.0 s")

    # Alert label
    if state["ack_required"]:
        ack_label.config(
            text="ALERT: Crying for a long time! Please acknowledge.",
            fg="red",
        )
    else:
        ack_label.config(text="No pending alerts.", fg="black")

def on_message(client, userdata, message):
    try:
        payload = json.loads(message.payload.decode("utf-8"))
    except Exception as e:
        print("Bad payload:", e)
        return

    now = time.time()
    state["last_update"] = now

    crying = bool(payload.get("crying"))
    state["crying"] = crying

    if crying:
        if state["cry_start"] is None:
            state["cry_start"] = now
    else:
        state["cry_start"] = None
        state["ack_required"] = False

    # Check if we should raise an alert
    if state["cry_start"] is not None:
        duration = now - state["cry_start"]
        if duration >= ALERT_SECONDS:
            state["ack_required"] = True

    log_event(payload)
    update_ui()

def on_ack_button():
    if state["ack_required"]:
        state["ack_required"] = False
        state["cry_start"] = None
        ack_label.config(text="Alert acknowledged.", fg="black")

        # Optionally send ACK back to Pi (not strictly needed for demo)
        ack_payload = json.dumps({"ack": True, "timestamp": time.time()})
        try:
            client.publish(TOPIC_ACK, ack_payload)
        except Exception as e:
            print("Failed to publish ack:", e)

def periodic_refresh():
    # just keep UI fresh (e.g. duration timer)
    update_ui()
    root.after(500, periodic_refresh)

# MQTT setup
client = mqtt.Client()

def on_connect(client, userdata, flags, rc):
    print("Connected to broker with result code", rc)
    client.subscribe(TOPIC_STATUS)

client.on_connect = on_connect
client.on_message = on_message

def start_mqtt():
    client.connect(BROKER_HOST, BROKER_PORT, 60)
    client.loop_start()

# Tkinter UI
root = tk.Tk()
root.title("Baby Cry Monitor - Parent Dashboard")

status_label = tk.Label(root, text="Status: unknown",
                        font=("Helvetica", 24), width=20)
status_label.pack(padx=20, pady=10)

time_label = tk.Label(root, text="Last update: (none)",
                      font=("Helvetica", 12))
time_label.pack(padx=20, pady=5)

duration_label = tk.Label(root, text="Crying duration: 0.0 s",
                          font=("Helvetica", 12))
duration_label.pack(padx=20, pady=5)

ack_label = tk.Label(root, text="No pending alerts.", font=("Helvetica", 12))
ack_label.pack(padx=20, pady=10)

ack_button = tk.Button(root, text="Acknowledge Crying", command=on_ack_button)
ack_button.pack(padx=20, pady=10)

# Start MQTT and UI loop
start_mqtt()
periodic_refresh()
root.mainloop()

client.loop_stop()
client.disconnect()
