"""Configuration model for de-identification pipeline."""

from __future__ import annotations

from pydantic import BaseModel, Field


class DetectorConfig(BaseModel):
    """PHI detection settings."""

    language: str = "en"
    score_threshold: float = Field(default=0.7, ge=0.0, le=1.0)
    entities: list[str] | None = None  # None = detect all


class TransformerConfig(BaseModel):
    """Transformation settings."""

    mode: str = Field(default="pseudonymize", pattern="^(pseudonymize|redact)$")
    date_shift_days: int = Field(default=0)  # 0 = random per session
    seed: int | None = None  # for reproducible fake data
    age_cap: int = Field(default=90)


class PipelineConfig(BaseModel):
    """Top-level pipeline configuration."""

    detector: DetectorConfig = DetectorConfig()
    transformer: TransformerConfig = TransformerConfig()
