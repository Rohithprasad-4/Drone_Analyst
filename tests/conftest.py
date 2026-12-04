import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from analyst.config import SiteConfig
from analyst.pipeline import Analyst, parse_frame_lines, parse_telemetry_lines


@pytest.fixture
def run():
    """run('00:00 text\\n00:01 text', telemetry='...', **config_overrides) -> Analysis"""
    def _run(frames: str, telemetry: str = "", **cfg):
        config = SiteConfig(**cfg)
        return Analyst(config).run(parse_telemetry_lines(telemetry), parse_frame_lines(frames))
    return _run
