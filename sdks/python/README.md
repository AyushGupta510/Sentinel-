# sentinel-sdk-python

Official lightweight Python SDK for **Project Sentinel**.

- Privacy by default (`capture_prompts=False`)
- Client-side PII and API-key redaction before telemetry leaves your app
- Bounded in-memory queue that never crashes or swallows exceptions in your host app

## Install

From this repository (local checkout):

```bash
pip install ./sdks/python
```

Directly from Git (before publishing to PyPI):

```bash
pip install "git+https://github.com/AyushGupta510/Sentinel-.git#subdirectory=sdks/python"
```

## Quick Start

```python
import os
from sentinel_sdk import Sentinel

sentinel = Sentinel(
    api_key=os.environ["SENTINEL_API_KEY"],
    endpoint=os.environ["SENTINEL_ENDPOINT"],  # e.g. https://api.sentinel.example.com
    environment=os.getenv("APP_ENV", "production"),
    service_name="my-python-app",
    auto_flush=True,
    capture_prompts=False,
)

try:
    with sentinel.track(
        feature="chat-endpoint",
        operation="chat",
        provider="openai",
        model="gpt-4o-mini",
    ) as span:
        span.record_tokens(input_tokens=420, output_tokens=180, cached_tokens=0)
finally:
    sentinel.flush()
```
