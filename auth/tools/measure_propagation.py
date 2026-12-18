"""Measure how long a group membership removed in Keycloak keeps granting access.

The layer's service account only reads, so you make the change yourself in the Keycloak admin
console while this tool watches. Run it from auth/ with the repository's .env:

    uv run --env-file ../.env python tools/measure_propagation.py --user john \
        --combination area=hr,level=2 --lifetime 30
"""

import argparse
import os
import time

from auth import (
    AuthorizationLayer,
    EntitlementLookupFailed,
    InvalidTags,
    KeycloakConfig,
    check_tags,
)
from auth.store_filter import document_metadata

KEYS = (
    "KEYCLOAK_URL",
    "KEYCLOAK_REALM",
    "KEYCLOAK_CLIENT_ID",
    "ENTITLEMENTS_CLIENT_ID",
    "ENTITLEMENTS_CLIENT_SECRET",
)


def config_from_environment() -> KeycloakConfig:
    """Read the realm and clients from the environment.

    Returns:
        The Keycloak configuration.

    Raises:
        SystemExit: A key is not set; the message names the key, never a value.
    """
    if missing := [key for key in KEYS if not os.environ.get(key)]:
        raise SystemExit(f"not set: {', '.join(missing)}; run with --env-file ../.env")
    return KeycloakConfig(
        url=os.environ["KEYCLOAK_URL"],
        realm=os.environ["KEYCLOAK_REALM"],
        client_id=os.environ["KEYCLOAK_CLIENT_ID"],
        entitlements_client_id=os.environ["ENTITLEMENTS_CLIENT_ID"],
        entitlements_client_secret=os.environ["ENTITLEMENTS_CLIENT_SECRET"],
    )


def parse_combinations(raw: list[str]) -> list[dict[str, str]]:
    """Turn "field=value,field=value" arguments into document combinations, one per argument.

    Args:
        raw: The --combination arguments.

    Returns:
        One combination per argument; the layer checks them against the definition.

    Raises:
        SystemExit: A part is not field=value.
    """
    combinations = []
    for item in raw:
        combination = {}
        for part in item.split(","):
            field, sep, value = part.partition("=")
            if not sep or not field.strip() or not value.strip():
                raise SystemExit(f"--combination {item!r} is not field=value,field=value")
            combination[field.strip()] = value.strip()
        combinations.append(combination)
    return combinations


def readable(layer: AuthorizationLayer, subject: str, tags: list[dict[str, str]]) -> bool:
    """Whether the layer, as it stands, lets the user read a document with these tags.

    It asks the same way a question does: the user's scope token, checked against the
    document's stored metadata.
    """
    token = layer.scope_for_subject(subject)
    return layer.verify(token, document_metadata(tags, layer.attributes))


def main() -> int:
    """Wait for the withdrawal in Keycloak, then time how long the layer keeps granting access.

    Two layers watch the same user: one with no cache sees the change the moment Keycloak
    stores it; the other uses the token lifetime under test. The delay is the time between them.

    Returns:
        The process exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--user", default="john")
    parser.add_argument(
        "--combination",
        action="append",
        default=[],
        help="field=value,field=value for one combination; repeatable",
    )
    parser.add_argument("--lifetime", type=int, default=30, help="scope token lifetime, seconds")
    parser.add_argument("--refresh", action="store_true", help="refresh as soon as it is seen")
    parser.add_argument("--poll", type=float, default=0.5, help="seconds between checks")
    parser.add_argument("--timeout", type=float, default=600, help="seconds to wait for you")
    args = parser.parse_args()
    raw = parse_combinations(args.combination or ["area=hr,level=2"])

    config = config_from_environment()
    # No audit path: measurements stay out of the real decision log.
    try:
        live = AuthorizationLayer.from_keycloak(config, 0, 10)
        cached = AuthorizationLayer.from_keycloak(config, args.lifetime, 10)
    except EntitlementLookupFailed as error:
        raise SystemExit(f"cannot read Keycloak: {error}") from error
    try:
        try:
            tags = check_tags(raw, live.attributes)
        except InvalidTags as error:
            raise SystemExit(f"--combination: {error}") from error
        subject = live.subject_of(args.user)
        if subject is None:
            raise SystemExit(f"no user {args.user} in realm {config.realm}")
        if not (readable(live, subject, tags) and readable(cached, subject, tags)):
            raise SystemExit(f"{args.user} cannot read {tags} now; choose another --combination")

        print(f"{args.user} can read a document tagged {tags}.")
        print(
            f"Now remove {args.user} from the group that grants it in the Keycloak admin "
            f"console (realm {config.realm})."
        )
        deadline = time.monotonic() + args.timeout
        while readable(live, subject, tags):
            if time.monotonic() > deadline:
                raise SystemExit("no change seen in Keycloak; nothing measured")
            readable(cached, subject, tags)  # keeps the cached token as a request would
            time.sleep(args.poll)
        withdrawn = time.monotonic()
        print("Seen in Keycloak. Timing the layer...")
        if args.refresh:
            cached.refresh(subject, by="measure_propagation")
        while readable(cached, subject, tags):
            if time.monotonic() > withdrawn + 3 * args.lifetime + 5:
                raise SystemExit("access was never withdrawn; is the token cache working?")
            time.sleep(args.poll / 10)
        delay = time.monotonic() - withdrawn
    except EntitlementLookupFailed as error:
        raise SystemExit(f"Keycloak could not be read: {error}") from error
    finally:
        live.close()
        cached.close()

    print("\n| Token lifetime (s) | Refresh | Access ended after (s) |")
    print("|---:|:---:|---:|")
    print(f"| {args.lifetime} | {'yes' if args.refresh else 'no'} | {delay:.2f} |")
    print(f"\nPut {args.user} back in the group before the next run.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
