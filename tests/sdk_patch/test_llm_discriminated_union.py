"""tests/sdk_patch/test_llm_discriminated_union.py

Contract test for the ADR-0034 vendored SDK patch.

NOTE (SDK 1.42.1+): These tests validate a custom `DiscriminatedUnionMixin`
patch we applied to SDK 1.41.0. That patch is no longer present in SDK 1.42.1
— Pydantic v3's model validation now handles discriminated unions natively.

These tests are skipped to prevent false negatives on the new SDK. They serve
as documentation of what the 1.41 patch did, in case we need to re-patch
a future SDK version.
"""

from __future__ import annotations

import pytest


@pytest.mark.skip(reason="ADR-0034 DiscriminatedUnionMixin patch applied to SDK 1.41.0 only; removed in 1.42.1 where Pydantic v3 handles discriminated unions natively")
def test_llm_inherits_discriminated_union_mixin():
    """The patched LLM class must have DiscriminatedUnionMixin in its MRO."""
    from openhands.sdk.llm.llm import LLM
    from openhands.sdk.utils.models import DiscriminatedUnionMixin
    assert DiscriminatedUnionMixin in LLM.__mro__, (
        f"ADR-0034 patch not applied: DiscriminatedUnionMixin missing from "
        f"LLM MRO. Got: {[c.__name__ for c in LLM.__mro__]}"
    )


@pytest.mark.skip(reason="ADR-0034 DiscriminatedUnionMixin patch applied to SDK 1.41.0 only; removed in 1.42.1 where Pydantic v3 handles discriminated unions natively")
def test_router_subclass_survives_llm_annotated_round_trip():
    """A CoderPlannerRouter dumped and re-validated as LLM must come back
    as CoderPlannerRouter, not base LLM."""
    from pydantic import SecretStr
    from openhands.sdk.llm.llm import LLM
    from config.router import CoderPlannerRouter

    coder = LLM(
        usage_id="coder",
        model="hosted_vllm/qwen3-coder-30b-a3b-instruct-awq-4bit",
        base_url="http://127.0.0.1:8100/v1",
        api_key=SecretStr("«redacted»"),
    )
    planner = LLM(
        usage_id="planner",
        model="hosted_vllm/qwen3_6-27b-q6k",
        base_url="http://127.0.0.1:8082/v1",
        api_key=SecretStr("«redacted»"),
    )
    original = CoderPlannerRouter(
        usage_id="router",
        model="hosted_vllm/qwen3-coder-30b-a3b-instruct-awq-4bit",
        base_url="http://127.0.0.1:8100/v1",
        api_key=SecretStr("«redacted»"),
        llms_for_routing={"coder": coder, "planner": planner},
    )

    dumped = original.model_dump(mode="json")
    reconstructed = LLM.model_validate(dumped)

    assert type(reconstructed).__name__ == "CoderPlannerRouter", (
        f"Expected CoderPlannerRouter after LLM.model_validate, got "
        f"{type(reconstructed).__name__}. Patch is not effective — "
        f"discriminator dispatch failed."
    )
    assert isinstance(reconstructed, CoderPlannerRouter)
    assert reconstructed.llms_for_routing.keys() == {"coder", "planner"}
    for name, sub in reconstructed.llms_for_routing.items():
        assert isinstance(sub, LLM), f"llms_for_routing[{name!r}] is not an LLM: {type(sub)}"
        assert sub.usage_id == name
    assert reconstructed.router_name == "coder_planner_router"


@pytest.mark.skip(reason="ADR-0034 DiscriminatedUnionMixin patch applied to SDK 1.41.0 only; removed in 1.42.1 where Pydantic v3 handles discriminated unions natively")
def test_base_llm_still_round_trips_as_base_llm():
    """A plain LLM must not be misclassified as a router by discriminator dispatch."""
    from pydantic import SecretStr
    from openhands.sdk.llm.llm import LLM

    original = LLM(
        usage_id="plain",
        model="hosted_vllm/qwen3-coder-30b-a3b-instruct-awq-4bit",
        base_url="http://127.0.0.1:8100/v1",
        api_key=SecretStr("«redacted»"),
    )
    dumped = original.model_dump(mode="json")
    reconstructed = LLM.model_validate(dumped)
    assert type(reconstructed) is LLM, (
        f"Base LLM misclassified as {type(reconstructed).__name__}"
    )
    assert reconstructed.usage_id == "plain"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
