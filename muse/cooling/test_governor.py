import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location('governor', Path(__file__).with_name('gpu-governor.py'))
governor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(governor)
DEFAULTS = {key: default for key, (_, _, default) in governor.BOUNDS.items()}


def simulate(ambient, resistance, load=1000, seconds=3600):
    sink = core = ambient + 20
    limit, previous, history = governor.SAFE_WATTS, None, []
    for step in range(seconds // governor.PERIOD):
        watts = min(load, limit)
        sink += (ambient + watts * (resistance - .04) - sink) * governor.PERIOD / 120
        core = round(sink + watts * .04)
        margin = DEFAULTS['core_target'] - core
        limit = governor.next_limit(limit, margin, margin if previous is None else previous, watts, DEFAULTS)
        previous = margin
        history.append((core, limit))
    return history


@pytest.mark.parametrize('ambient,resistance', [(35, .2), (45, .2), (30, .18), (50, .17)])
def test_holds_target_without_overshoot(ambient, resistance):
    history = simulate(ambient, resistance)
    settled = history[900:]
    assert max(core for core, _ in history) <= 81
    assert all(77 <= core <= 79 for core, _ in settled)
    assert max(limit for _, limit in settled) - min(limit for _, limit in settled) <= 25


def test_cool_card_reaches_ceiling_and_idle_does_not_wind_up():
    assert simulate(20, .12)[-1][1] == 300
    assert simulate(20, .12, load=30)[-1][1] == governor.SAFE_WATTS


def test_settings_are_clamped(tmp_path):
    path = tmp_path / 'config.json'
    path.write_text('{"core_target": 120, "max_watts": 9999, "clock_offset": -50}')
    chosen = governor.settings(path)
    assert (chosen['core_target'], chosen['max_watts'], chosen['clock_offset']) == (82, 350, 0)
    path.write_text('[broken')
    assert governor.settings(path) == DEFAULTS
