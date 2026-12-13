"""Single read path for delivery data. Agent and evaluator call db(); it is served from SQLite + an in-memory cache."""
from store import campaign as db  # noqa: F401
