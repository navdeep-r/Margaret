"""Shared pytest fixtures loading real config files from config/."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import Settings
from app.simulation.behaviour import BehaviourEngine, load_behaviour_rules
from app.simulation.consent import ConsentPolicyEngine
from app.simulation.evaluator import load_evaluation_rubric
from app.simulation.memory import MemoryEngine
from app.simulation.persona import load_persona_config

REPO_ROOT = Path(__file__).resolve().parents[3]
CONFIG_DIR = REPO_ROOT / "config"
PROMPTS_DIR = REPO_ROOT / "backend" / "app" / "prompts"


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        app_env="test",
        config_dir=CONFIG_DIR,
        prompts_dir=PROMPTS_DIR,
        developer_diagnostics=True,
        groq_api_key="",
        cartesia_api_key="",
        vocal_analysis_enabled=False,
        rate_limit_requests_per_minute=100,
    )


@pytest.fixture
def persona():
    return load_persona_config(CONFIG_DIR)


@pytest.fixture
def rules():
    return load_behaviour_rules(CONFIG_DIR)


@pytest.fixture
def rubric():
    return load_evaluation_rubric(CONFIG_DIR)


@pytest.fixture
def behaviour_engine(rules):
    return BehaviourEngine(rules)


@pytest.fixture
def consent_engine(rules):
    return ConsentPolicyEngine(rules.consent_policy)


@pytest.fixture
def memory_engine(persona):
    return MemoryEngine(persona)
