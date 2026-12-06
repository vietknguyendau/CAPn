"""Versioned model settings. Every number a model uses that isn't learned lives in model/config/*.json."""
import json
import os

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config")


def load(name: str) -> dict:
    with open(os.path.join(_DIR, f"{name}.json")) as f:
        return json.load(f)
