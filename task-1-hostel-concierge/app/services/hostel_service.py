import json
from pathlib import Path

from app.models.hostel import HostelData


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_FILE = PROJECT_ROOT / "data" / "hostel-data.json"


def load_hostel_data(path: Path | None = None) -> HostelData:
    """Load and validate the mock hostel data from JSON."""
    data_file = path or DEFAULT_DATA_FILE
    if not data_file.is_file():
        raise FileNotFoundError(f"Hostel data file not found: {data_file}")

    with data_file.open("r", encoding="utf-8") as file:
        raw_data = json.load(file)

    return HostelData.model_validate(raw_data)
