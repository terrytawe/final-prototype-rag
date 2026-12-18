"""Keycloak reads: the endpoints and parameters used, the service token, and failing closed."""

import httpx
import pytest
from keycloak_fake import CLIENT_UUID, CONFIG, SERVICE_TOKEN, subject

from auth import entitlements
from auth.entitlements import EntitlementLookupFailed, Entitlements, KeycloakConfig


@pytest.fixture
def reader(realm):
    return Entitlements(CONFIG, realm.client())


def test_effective_roles_include_group_composites_and_their_attributes(realm, reader):
    roles = {role.name: role for role in reader.roles_of(subject("john"))}
    assert set(roles) == {
        "hr_documents_reader",
        "hr_documents_reader.authorization_1",
        "it_documents_reader",
        "it_documents_reader.authorization_1",
    }
    assert roles["hr_documents_reader.authorization_1"].attributes["level"] == ["1,2"]
    assert roles["hr_documents_reader"].attributes == {}


def test_the_documented_endpoints_and_parameters_are_used(realm, reader):
    reader.roles_of(subject("john"))
    lookup, mapping = [r for r in realm.requests if r.url.path.startswith("/admin/")]
    assert lookup.url.path == "/admin/realms/project/clients"
    assert lookup.url.params["clientId"] == "project"
    assert mapping.url.path == (
        f"/admin/realms/project/users/{subject('john')}"
        f"/role-mappings/clients/{CLIENT_UUID}/composite"
    )
    # The default brief representation leaves the attributes out.
    assert mapping.url.params["briefRepresentation"] == "false"
    assert mapping.headers["Authorization"] == f"Bearer {SERVICE_TOKEN}"


def test_the_service_token_and_client_id_are_fetched_once(realm, reader):
    for name in ("john", "mary", "bob"):
        reader.roles_of(subject(name))
    assert realm.calls["token"] == 1
    lookups = [r for r in realm.requests if r.url.path == "/admin/realms/project/clients"]
    assert len(lookups) == 1


def test_a_service_token_near_expiry_is_renewed(realm, reader, monkeypatch):
    monkeypatch.setattr(entitlements, "TOKEN_MARGIN_SECONDS", 300)
    reader.check_reachable()
    reader.check_reachable()
    assert realm.calls["token"] == 2


def test_users_are_read_page_by_page(realm, reader, monkeypatch):
    monkeypatch.setattr(entitlements, "PAGE_SIZE", 3)
    users = reader.users()
    assert [user.username for user in users] == sorted(realm.memberships)
    assert all(user.enabled for user in users)


def test_roles_are_read_page_by_page_with_attributes(realm, reader, monkeypatch):
    monkeypatch.setattr(entitlements, "PAGE_SIZE", 4)
    roles = {role.name: role for role in reader.roles()}
    assert set(roles) == set(realm.roles)
    assert roles["authorization_object.document"].attributes["fields"] == ["area, level"]


def test_user_lookups(realm, reader):
    realm.disabled.add("bob")
    assert reader.user(subject("bob")).enabled is False
    assert reader.user("id-nobody") is None
    assert reader.subject_of(" John ") == subject("john")
    assert reader.subject_of("nobody") is None


def test_a_missing_role_is_a_failure_not_an_empty_answer(reader):
    with pytest.raises(EntitlementLookupFailed, match="no role"):
        reader.role("authorization_object.missing")


def test_an_unknown_client_fails(realm):
    config = CONFIG.model_copy(update={"client_id": "elsewhere"})
    with pytest.raises(EntitlementLookupFailed, match="no client elsewhere"):
        Entitlements(config, realm.client()).roles_of(subject("john"))


@pytest.mark.parametrize(
    "break_it",
    [
        lambda realm: setattr(realm, "down", True),
        lambda realm: setattr(realm, "admin_status", 401),
        lambda realm: setattr(realm, "admin_status", 500),
    ],
    ids=["unreachable", "admin api refused", "server error"],
)
def test_every_kind_of_failure_raises(realm, reader, break_it):
    break_it(realm)
    with pytest.raises(EntitlementLookupFailed):
        reader.roles_of(subject("john"))


def test_a_wrong_secret_fails(realm):
    config = KeycloakConfig(**(CONFIG.model_dump() | {"entitlements_client_secret": "wrong"}))
    with pytest.raises(EntitlementLookupFailed, match="no service token"):
        Entitlements(config, realm.client()).check_reachable()


def test_a_timeout_or_unreadable_answer_fails():
    def slow(request):
        raise httpx.ReadTimeout("timed out", request=request)

    def garbled(request):
        return httpx.Response(200, text="<html>")

    for handler in (slow, garbled):
        reader = Entitlements(CONFIG, httpx.Client(transport=httpx.MockTransport(handler)))
        with pytest.raises(EntitlementLookupFailed):
            reader.check_reachable()
