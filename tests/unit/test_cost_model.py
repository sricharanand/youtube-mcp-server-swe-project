"""Method and workflow costs (TQ-6)."""

import pytest

from ytintel.domain import cost_model
from ytintel.domain.models import CostEstimate, QuotaBucket


@pytest.mark.req("IF-SW-7", "C-2")
def test_only_search_uses_the_search_bucket() -> None:
    search = [m for m, (b, _) in cost_model.METHOD_COSTS.items() if b is QuotaBucket.SEARCH]
    assert search == ["search.list"]


@pytest.mark.req("FR-5.8", "AUTH-7")
@pytest.mark.parametrize(("videos", "units"), [(0, 51), (8, 451), (10, 551)])
def test_create_cost_counts_the_channel_check(videos: int, units: int) -> None:
    assert cost_model.create_playlist(videos) == CostEstimate(0, units)


@pytest.mark.req("PERF-2", "FR-1.2")
def test_similar_videos_stays_within_its_limits() -> None:
    assert cost_model.similar_videos().searches <= 3
    assert cost_model.similar_videos().units <= 10


@pytest.mark.req("AUTH-7", "FR-5.10")
def test_preview_with_candidate_ids_needs_no_search() -> None:
    assert cost_model.preview(candidate_ids=50) == CostEstimate(0, 1)
    assert cost_model.preview().searches == 3


@pytest.mark.req("AUTH-7")
def test_user_data_workflows_are_bounded() -> None:
    assert cost_model.engagement().units <= 40
    assert cost_model.recommend().units <= 40
    assert cost_model.quota_status() == CostEstimate(0, 0)
