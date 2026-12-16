#!/usr/bin/env python3
"""
ETH SURVIVAL GUARD — Pre-Crash Watchdog for 5.3 ETH ($5,500 Floor)
Alerts your phone via ntfy.sh BEFORE your Robinhood stack hits $5,500 ($1,037.74/ETH).
Run continuously on PC:  python eth_guard.py --loop
Run single check (Cron/GitHub): python eth_guard.py
"""

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
import requests

# --- YOUR EXACT SETTINGS ---
ETH_HOLDINGS = 5.3
SURVIVAL_FLOOR_USD = 5500.0
NTFY_TOPIC = "eflores-eth-guard-5500"  # <-- Match this to your ntfy phone app topic
STATE_FILE = Path("eth_guard_state.json")

# Escalating pre-crash triggers (gives you time to cancel GTC orders & sell before $5,500)
TIERS = [
    {"level": 3, "price": 1065.0, "priority": "urgent",  "title": "RED ALERT: EXIT ETH NOW ($5,645 left)"},
    {"level": 2, "price": 1135.0, "priority": "high",    "title": "ORANGE WARNING: ETH < $1,135 ($6,015 left)"},
    {"level": 1, "price": 1250.0, "priority": "default", "title": "YELLOW WATCH: ETH Broke Dec Low ($6,625 left)"},
]


def get_live_eth_price() -> float:
    """Pulls real-time spot price from Coinbase with Kraken fallback."""
    try:
        r = requests.get("https://api.coinbase.com/v2/prices/ETH-USD/spot", timeout=8)
        r.raise_for_status()
        return float(r.json()["data"]["amount"])
    except Exception:
        r = requests.get("https://api.kraken.com/0/public/Ticker?pair=ETHUSD", timeout=8)
        r.raise_for_status()
        pair_data = next(iter(r.json()["result"].values()))
        return float(pair_data["c"][0])


def send_phone_alert(title: str, body: str, priority: str = "high") -> None:
    if not NTFY_TOPIC or NTFY_TOPIC == "CHANGE-ME":
        print(f"[ALERT PREVIEW] {title} | {body}")
        return
    requests.post(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=body.encode("utf-8"),
        headers={"Title": title, "Priority": priority, "Tags": "warning,chart_with_downwards_trend"},
        timeout=10,
    )


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {"last_level": 0, "last_alert_price": 99999.0}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2))


def check_once() -> None:
    px = get_live_eth_price()
    stack_val = px * ETH_HOLDINGS
    cushion = stack_val - SURVIVAL_FLOOR_USD
    floor_px = SURVIVAL_FLOOR_USD / ETH_HOLDINGS
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    state = load_state()
    triggered = next((t for t in TIERS if px <= t["price"]), None)

    status_tag = f"TIER {triggered['level']}" if triggered else "SAFE"
    print(
        f"[{ts}] ETH: ${px:,.2f} | 5.3 ETH = ${stack_val:,.2f} | "
        f"Cushion above $5.5k: +${cushion:,.2f} (Floor: ${floor_px:,.2f}) | {status_tag}"
    )

    if triggered:
        # Alert immediately if entering a worse tier, or if price drops another $20 inside Red Alert
        worse_tier = triggered["level"] > state["last_level"]
        further_drop = (triggered["level"] == 3) and (px <= state["last_alert_price"] - 20.0)

        if worse_tier or further_drop:
            msg = (
                f"ETH Spot: ${px:,.2f}\n"
                f"Your 5.3 ETH Value: ${stack_val:,.2f}\n"
                f"Cushion to $5,500 Floor: +${cushion:,.2f} (${floor_px:,.2f}/ETH)\n"
                f"Action: Open Robinhood -> Cancel GTC limit sells -> Market Sell if needed."
            )
            send_phone_alert(triggered["title"], msg, triggered["priority"])
            save_state({"last_level": triggered["level"], "last_alert_price": px})
    elif px > 1280.0 and state["last_level"] != 0:
        # Reset state once ETH safely recovers above $1,280
        save_state({"last_level": 0, "last_alert_price": 99999.0})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--loop", action="store_true", help="Run continuously every 60 seconds")
    parser.add_argument("--test", action="store_true", help="Send a test notification to your phone")
    args = parser.parse_args()

    if args.test:
        px = get_live_eth_price()
        send_phone_alert(
            "ETH Guard Connected",
            f"Live ETH: ${px:,.2f} | 5.3 ETH = ${px * ETH_HOLDINGS:,.2f}. Watching your $5,500 floor.",
            "default",
        )
        print("Test alert sent to ntfy!")
        return

    if args.loop:
        print("ETH Survival Guard running 60s loop. Press Ctrl+C to stop.")
        while True:
            try:
                check_once()
            except Exception as e:
                print(f"[!] Check error: {e}")
            time.sleep(60)
    else:
        check_once()


if __name__ == "__main__":
    main()
