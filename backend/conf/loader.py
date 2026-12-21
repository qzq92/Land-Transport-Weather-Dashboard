"""Load static backend configuration from YAML."""

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

CONFIG_PATH = Path(__file__).with_name("data_source_config.yml")


@lru_cache(maxsize=1)
def load_config() -> dict[str, Any]:
    """Read and validate the static backend configuration."""
    with CONFIG_PATH.open(encoding="utf-8") as stream:
        config = yaml.safe_load(stream)
    if not isinstance(config, dict):
        raise TypeError("backend configuration must be a YAML mapping")
    return config


CONFIG = load_config()
