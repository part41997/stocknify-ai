"""Five-session swing prediction model interface."""

from app.core.config import get_settings
from app.ml.artifacts import load_latest


class SwingModel:
    def __init__(self) -> None:
        self.model_name = get_settings().swing_model_name

    def is_trained(self) -> bool:
        return load_latest(self.model_name) is not None
