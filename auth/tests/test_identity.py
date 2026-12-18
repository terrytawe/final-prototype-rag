"""Access tokens are accepted only when signed by the realm, for this client, current and Bearer."""

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from keycloak_fake import CONFIG, subject

from auth import identity
from auth.identity import InvalidToken, KeysUnavailable, TokenVerifier


@pytest.fixture
def verifier(realm):
    return TokenVerifier(CONFIG, realm.client())


def test_a_valid_access_token_gives_its_subject(realm, verifier):
    assert verifier.subject(realm.access_token("john")) == subject("john")


def test_audience_may_be_a_single_string(realm, verifier):
    assert verifier.subject(realm.access_token("john", aud="project")) == subject("john")


@pytest.mark.parametrize(
    ("claims", "message"),
    [
        ({"iss": "http://keycloak.test/realms/other"}, "issuer"),
        ({"aud": ["account"]}, "(?i)audience"),
        ({"exp": int(time.time()) - 10}, "expired"),
        ({"typ": "ID"}, "not an access token"),
        ({"sub": None}, "sub"),
    ],
    ids=["wrong issuer", "wrong audience", "expired", "id token", "no subject"],
)
def test_tokens_failing_a_claim_check_are_refused(realm, verifier, claims, message):
    with pytest.raises(InvalidToken, match=message):
        verifier.verify(realm.access_token("john", **claims))


def test_a_token_signed_with_another_key_under_the_realm_key_id_is_refused(realm, verifier):
    forger = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(InvalidToken, match="Signature"):
        verifier.verify(realm.access_token("john", key=forger))


def test_unsigned_and_symmetric_tokens_are_refused(verifier):
    claims = {"sub": "x", "aud": "project", "typ": "Bearer"}
    for token in (
        jwt.encode(claims, None, algorithm="none"),
        jwt.encode(claims, "a-shared-secret-of-enough-length-1234", algorithm="HS256"),
    ):
        with pytest.raises(InvalidToken, match="unexpected algorithm"):
            verifier.verify(token)


def test_garbage_is_refused(verifier):
    with pytest.raises(InvalidToken, match="malformed"):
        verifier.verify("not-a-token")


def test_keys_are_fetched_once_and_reused(realm, verifier):
    for _ in range(3):
        verifier.verify(realm.access_token("john"))
    assert realm.calls["certs"] == 1


def test_an_unknown_key_id_refetches_the_keys_after_rotation(realm, verifier, monkeypatch):
    monkeypatch.setattr(identity, "REFETCH_SECONDS", 0.0)
    verifier.verify(realm.access_token("john"))
    realm.rotate_key()
    assert verifier.subject(realm.access_token("john")) == subject("john")
    assert realm.calls["certs"] == 2


def test_forged_key_ids_cannot_make_every_request_call_keycloak(realm, verifier):
    verifier.verify(realm.access_token("john"))
    for n in range(5):
        with pytest.raises(InvalidToken, match="no realm signing key"):
            verifier.verify(realm.access_token("john", kid=f"forged-{n}"))
    assert realm.calls["certs"] == 1


def test_unreachable_keys_are_reported_not_treated_as_invalid(realm, verifier):
    token = realm.access_token("john")
    realm.down = True
    with pytest.raises(KeysUnavailable):
        verifier.verify(token)
