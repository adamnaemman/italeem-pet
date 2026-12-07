"""Sumber data peristiwa.

- `sample.py`  : peristiwa contoh (demo tanpa sambungan sebenar)
- `hook.py`    : antara muka `EventSource` + adapter JSON, untuk sambung ke data sebenar
"""

from app.sources.sample import SampleSource
from app.sources.hook import EventSource, JsonFileSource, LiveSourceStub

__all__ = ["SampleSource", "EventSource", "JsonFileSource", "LiveSourceStub"]
