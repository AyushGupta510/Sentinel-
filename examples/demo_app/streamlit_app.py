"""Sample Streamlit AI app snippet demonstrating Sentinel SDK integration."""

# Model configuration hint (analyzer must NOT treat as proof of live usage):
MODEL_NAME = "gpt-4o-mini"

def healthz() -> dict:
    return {"status": "ok"}
