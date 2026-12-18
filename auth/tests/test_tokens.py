"""The scope token cache: lifetime, eviction, invalidation, and never caching a failure."""

from datetime import UTC, datetime, timedelta

import pytest
from conftest import grant

from auth.entitlements import EntitlementLookupFailed
from auth.scope_token import TokenCache


class Clock:
    def __init__(self):
        self.moment = datetime(2026, 1, 1, tzinfo=UTC)

    def __call__(self):
        return self.moment

    def advance(self, seconds):
        self.moment += timedelta(seconds=seconds)


class Resolver:
    def __init__(self):
        self.calls = []
        self.grants = {"alice": [grant(country="KE", sector="ENERGY")], "nobody": []}
        self.failing = False

    def __call__(self, subject):
        self.calls.append(subject)
        if self.failing:
            raise EntitlementLookupFailed("down")
        return subject, self.grants[subject]


@pytest.fixture
def setup():
    resolve, clock = Resolver(), Clock()
    return TokenCache(resolve, lifetime_seconds=60, max_users=2, now=clock), resolve, clock


def test_token_is_reused_within_its_lifetime(setup):
    cache, resolve, clock = setup
    first = cache.get("alice")
    assert first.source == "live" and first.username == "alice"
    assert first.expires_at - first.issued_at == timedelta(seconds=60)
    clock.advance(59)
    assert cache.get("alice").source == "cache"
    assert resolve.calls == ["alice"]


def test_expired_token_is_looked_up_again(setup):
    cache, resolve, clock = setup
    cache.get("alice")
    clock.advance(60)
    assert cache.get("alice").source == "live"
    assert resolve.calls == ["alice", "alice"]


def test_a_failing_lookup_is_never_covered_by_an_expired_token(setup):
    cache, resolve, clock = setup
    cache.get("alice")
    clock.advance(60)
    resolve.failing = True
    with pytest.raises(EntitlementLookupFailed):
        cache.get("alice")
    assert len(cache) == 0


def test_an_empty_token_is_a_valid_cached_answer(setup):
    cache, _, _ = setup
    assert cache.get("nobody").is_empty
    assert cache.get("nobody").source == "cache"


def test_least_recently_used_person_is_evicted(setup):
    cache, resolve, _ = setup
    resolve.grants["bob"] = []
    for person in ("alice", "nobody", "alice", "bob"):
        cache.get(person)
    resolve.calls.clear()
    cache.get("alice")
    cache.get("nobody")
    assert resolve.calls == ["nobody"]


def test_people_never_share_a_token(setup):
    cache, _, _ = setup
    cache.get("alice")
    assert cache.get("nobody").is_empty


def test_invalidated_token_is_looked_up_at_once(setup):
    cache, resolve, _ = setup
    cache.get("alice")
    assert cache.invalidate("alice")
    assert cache.get("alice").source == "live"
    assert resolve.calls == ["alice", "alice"]


def test_invalidation_matches_the_subject_exactly(setup):
    cache, _, _ = setup
    cache.get("alice")
    assert not cache.invalidate("ALICE")
    assert len(cache) == 1


def test_invalidate_all_empties_the_cache(setup):
    cache, _, _ = setup
    cache.get("alice")
    cache.get("nobody")
    assert cache.invalidate_all() == 2
    assert len(cache) == 0
