"""Detection configuration: the values kept in Redis, or the defaults of the server's settings."""

from pydantic import BaseModel, Field
from redis import Redis

from app.core.config import get_settings

KEY = "detection:config"


class DetectionConfig(BaseModel):
    time_window_minutes: int = Field(ge=1, le=1440)
    block_threshold: int = Field(ge=2)  # different households; one alone never confirms an outage
    colony_block_ratio: float = Field(gt=0, le=1)
    duplicate_window_minutes: int = Field(ge=1, le=1440)


def load_config(redis: Redis) -> DetectionConfig:
    settings = get_settings()
    defaults = {name: getattr(settings, name) for name in DetectionConfig.model_fields}
    return DetectionConfig(**{**defaults, **redis.hgetall(KEY)})
