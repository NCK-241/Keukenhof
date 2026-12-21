"""Opt-in server-side binding of approved verifiers to distinct synthetic roles."""
from dataclasses import dataclass
from functools import lru_cache
import hmac
import json
import os
import re

_MAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+", re.ASCII)


@dataclass(frozen=True, repr=False)
class Binding:
    login: str
    verifier: str
    actor: str
    role: str


class ExistingAuth:
    def __init__(self, prefix, slots, verifier_format):
        mode = os.environ.get(f"{prefix}_AUTH_MODE", "demo")
        raw = os.environ.get(f"{prefix}_EXISTING_AUTH_JSON", "")
        self.active = mode == "existing"
        self._by_login = {}
        self._by_actor = {}
        self._canonical = b""
        deny = RuntimeError("Invalid existing-account binding configuration.")
        if mode not in {"demo", "existing"} or (not self.active and raw):
            raise deny
        if not self.active:
            return
        if not raw or len(raw) > 8192:
            raise deny

        def strict_pairs(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise deny
                result[key] = value
            return result

        try:
            config = json.loads(raw, object_pairs_hook=strict_pairs)
        except (ValueError, RuntimeError, RecursionError):
            raise deny from None
        if not isinstance(config, dict) or not config or config.keys() - slots.keys():
            raise deny
        actor_names = set(actor for actor, _ in slots.values())
        for slot, record in config.items():
            if not isinstance(record, dict) or record.keys() != {"login", "verifier"}:
                raise deny
            login, verifier = record["login"], record["verifier"]
            if not isinstance(login, str) or not isinstance(verifier, str):
                raise deny
            login = login.strip().lower()
            try:
                valid_verifier = len(verifier) <= 240 and verifier_format(verifier)
            except (ValueError, TypeError, OverflowError):
                valid_verifier = False
            if (not 3 <= len(login) <= 254 or not _MAIL.fullmatch(login) or not valid_verifier
                or login in actor_names or login in self._by_login):
                raise deny
            actor, role = slots[slot]
            binding = Binding(login, verifier, actor, role)
            self._by_login[login] = self._by_actor[actor] = binding
        self._canonical = json.dumps(config, sort_keys=True, ensure_ascii=True).encode("ascii")

    def resolve(self, login, password, verifier):
        item = self._by_login.get(login)
        candidate = item or next(iter(self._by_login.values()), None)
        if candidate is None:
            return None
        try:
            return item if verifier(password, candidate.verifier) else None
        except (ValueError, TypeError, OverflowError):
            return None

    def scope(self, signing_secret):
        if not self.active:
            return None
        return hmac.digest(signing_secret.encode(), b"approved-demo-auth-v1\0" + self._canonical, "sha256").hex()

    def permits(self, user):
        item = self._by_actor.get(user.email if user else None)
        return bool(item and item.role == user.role)

    @property
    def actor_roles(self):
        return {a: item.role for a, item in self._by_actor.items()}

from database import DEMO_ADMIN, DEMO_CUSTOMER, DEMO_SELLER, session_secret


def native_format(verifier):
    match = re.fullmatch(r"([1-9][0-9]{4,6}):[0-9a-f]{32}:[0-9a-f]{64}", verifier)
    return bool(match and 100000 <= int(match[1]) <= 1000000)


existing = ExistingAuth("KEUKENHOF", {
    "buyer": (DEMO_CUSTOMER, "customer"),
    "seller": (DEMO_SELLER, "seller"),
    "admin": (DEMO_ADMIN, "admin"),
}, native_format)


@lru_cache(maxsize=1)
def session_scope():
    return existing.scope(session_secret()) if existing.active else None
