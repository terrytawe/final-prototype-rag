"""Check, per Keycloak user, that the store admits exactly what `reaches` allows."""

import argparse
import json

from auth import AuthorizationLayer, EntitlementLookupFailed, InvalidTags, check_tags
from auth.grants import Attributes, reaches

from scope.indexing import open_collection
from scope.settings import ConfigurationError, get_settings


def manifest_tags(path, attributes: Attributes) -> dict[str, list[dict[str, str]]]:
    """Every manifest entry's checked combinations, keyed by document name.

    Entries whose tags are not valid combinations are skipped: the indexer holds them back,
    so the store has nothing of theirs to compare.

    Args:
        path: The manifest file.
        attributes: The document attributes.

    Returns:
        The combinations per document; empty when there is no manifest.
    """
    if not path.exists():
        return {}
    tags = {}
    for entry in json.loads(path.read_text())["documents"]:
        try:
            tags[entry["file"]] = check_tags(entry.get("tags"), attributes)
        except InvalidTags:
            continue
    return tags


def main() -> int:
    """Print ok or MISMATCH per user with their document count.

    Checks every holder of an authorization role, plus anyone named with --users.

    Returns:
        1 if any user's store results differ from the role rules or Keycloak cannot be read,
        otherwise 0.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--users", nargs="*", default=[], help="also check these usernames")
    parser.add_argument("--document", help="also say whether each user can read this document")
    args = parser.parse_args()

    settings = get_settings()
    try:
        # No audit path: these checks are not reads by the people named.
        layer = AuthorizationLayer.from_keycloak(
            settings.keycloak_config(),
            settings.entitlements.token_lifetime_seconds,
            settings.entitlements.cache_max_users,
        )
    except (ConfigurationError, EntitlementLookupFailed) as error:
        print(f"cannot start: {error}")
        return 1
    try:
        return check(layer, settings, args.users, args.document)
    except EntitlementLookupFailed as error:
        print(f"Keycloak could not be read: {error}")
        return 1
    finally:
        layer.close()


def check(layer: AuthorizationLayer, settings, extra: list[str], focus: str | None) -> int:
    """Compare the store's answer with the role rules for each user and print the verdicts.

    Args:
        layer: The authorization layer.
        settings: The application settings.
        extra: Usernames to check besides the role holders.
        focus: A document name to report on per user, or None.

    Returns:
        1 if any user's results differ, otherwise 0.
    """
    collection = open_collection(settings)
    tags = manifest_tags(settings.admin_manifest_path, layer.attributes)
    indexed = {m["document_name"] for m in collection.get(include=["metadatas"])["metadatas"]}
    tags = {name: t for name, t in tags.items() if name in indexed}

    holders = {holder for role in layer.roles() for holder in role.holders}
    mismatches = 0
    for username in sorted(holders | {name.lower() for name in extra}):
        subject = layer.subject_of(username)
        if subject is None:
            print(f"{username:14} no such user")
            continue
        token = layer.scope_for_subject(subject)
        if not layer.may_read(token):
            print(f"{username:14} 403")
            continue
        outcome = layer.read_filter(token)
        got = set()
        if outcome.kind != "nothing":
            rows = collection.get(where=outcome.where, include=["metadatas"])["metadatas"]
            got = {m["document_name"] for m in rows}
        want = {
            name
            for name, t in tags.items()
            if any(reaches(grant, t, layer.attributes) for grant in token.grants)
        }
        mismatches += got != want
        note = f"  reads {focus}: {'yes' if focus in got else 'no'}" if focus else ""
        verdict = "ok" if got == want else "MISMATCH"
        print(f"{username:14} {verdict:8} {len(got):3} documents{note}")
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
