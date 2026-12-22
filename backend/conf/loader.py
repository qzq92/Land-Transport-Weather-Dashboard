"""Load and expose static data-provider configuration.

The YAML file is resolved beside this module, validated as a mapping, and
loaded into ``CONFIG`` when the module is imported.
"""

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

CONFIG_PATH = Path(__file__).with_name("data_source_config.yml")


@lru_cache(maxsize=1)
def load_config() -> dict[str, Any]:
    """Read and validate the static backend configuration.

    Successfully loaded configuration is cached so repeated calls do not
    reread the YAML file.

    Returns:
        The parsed top-level YAML mapping.

    Raises:
        OSError: If the configuration file cannot be read.
        TypeError: If the YAML document is not a mapping.
        yaml.YAMLError: If the YAML document is malformed.

    Examples:
        Check that a configured provider endpoint is available:

        ```python
        "TRAFFIC_IMAGES_API_URL" in load_config()
        ```
    """
    with CONFIG_PATH.open(encoding="utf-8") as stream:
        config = yaml.safe_load(stream)
    if not isinstance(config, dict):
        raise TypeError("backend configuration must be a YAML mapping")
    return config


CONFIG = load_config()
