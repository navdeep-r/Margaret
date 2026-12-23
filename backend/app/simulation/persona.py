"""Static persona loader from config/margaret.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


class ConcernSpec(BaseModel):
    id: str
    label: str
    description: str


class InitialScenarioSpec(BaseModel):
    time_of_day: str
    setting: str
    context: str
    opening_line: str
    opening_delivery: str = "hesitant"
    initial_consent_status: str = "refused"


class PersonaConfig(BaseModel):
    """Typed representation of Margaret's fictional persona configuration."""

    name: str
    age: int
    residence: str
    condition: str
    pronouns: str = "she/her"
    personality: list[str] = Field(default_factory=list)
    initial_concerns: list[ConcernSpec] = Field(default_factory=list)
    preferences: list[str] = Field(default_factory=list)
    initial_scenario: InitialScenarioSpec
    rules: list[str] = Field(default_factory=list)
    mild_memory_loss_cues: list[str] = Field(default_factory=list)
    forbidden_phrases: list[str] = Field(default_factory=list)
    canonical_fallbacks: dict[str, str] = Field(default_factory=dict)

    def to_prompt_context(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "age": self.age,
            "residence": self.residence,
            "condition": self.condition,
            "personality": self.personality,
            "preferences": self.preferences,
            "initial_scenario": self.initial_scenario.context,
            "rules": self.rules,
        }

    def fallback_for(self, key: str) -> str:
        return self.canonical_fallbacks.get(
            key,
            self.canonical_fallbacks.get(
                "refuse", "No, I don't feel ready for a shower just now."
            ),
        )


def load_persona_config(config_dir: Path) -> PersonaConfig:
    path = config_dir / "margaret.yaml"
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return PersonaConfig.model_validate(raw)
