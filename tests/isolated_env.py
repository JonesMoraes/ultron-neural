"""Keep OS prerequisites when tests clear the application environment."""

import os
from unittest.mock import patch


def isolated_env(values):
    required = {
        key: os.environ[key]
        for key in ("SYSTEMROOT", "DBUS_SESSION_BUS_ADDRESS")
        if key in os.environ
    }
    return patch.dict(os.environ, {**required, **values}, clear=True)
