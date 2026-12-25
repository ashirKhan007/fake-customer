"""Settings file. Passwords are never in it: password_env names an environment variable."""
import os
import sys

import yaml


def load(path):
    with open(path) as f:
        config = yaml.safe_load(f)
    for section in ("site", "owner"):
        if section not in config:
            sys.exit(f"{path}: the section '{section}' is missing")
    for section in ("owner", "customer", "control"):
        part = config.get(section)
        if part and "password_env" in part:
            name = part.pop("password_env")
            if name not in os.environ:
                sys.exit(f"{path}: set the environment variable {name}")
            part["password"] = os.environ[name]
    return config
