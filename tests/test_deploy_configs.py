import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def cfg(name):
    return json.loads((ROOT / "user_data" / name).read_text())


def compose_strategy(service):
    s = (ROOT / "docker-compose.yml").read_text()
    block = s.split(f"  {service}:\n", 1)[1].split("\n  freqtrade", 1)[0]
    return re.search(r"--strategy (\w+)", block).group(1)


def test_paper_challenger_runs_v14_with_24h_resting_entries():
    c = cfg("config.vb.json")
    assert c["dry_run"] is True and c["cqp_bot_name"] == "volume-breakout-v1"
    assert c["unfilledtimeout"] == {"entry": 1440, "exit": 30, "unit": "minutes"}
    assert compose_strategy("freqtrade-vb") == "VolumeBreakoutV1_4"


def test_live_bot_unchanged_by_paper_deployments():
    c = cfg("config.live.json")
    assert c["unfilledtimeout"]["entry"] == 30 and c["entry_pricing"]["price_side"] == "other"
    assert compose_strategy("freqtrade-live") == "VolumeBreakoutV1"


def test_all_paper_bots_dry_run():
    for name in ("config.json", "config.vb.json", "config.tb.json"):
        assert cfg(name)["dry_run"] is True, name
