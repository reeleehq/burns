"""Collection guard: ``burns.an_engine`` needs the optional ``an`` extra."""

import importlib.util

collect_ignore = [] if importlib.util.find_spec("an") else ["burns/an_engine.py"]
