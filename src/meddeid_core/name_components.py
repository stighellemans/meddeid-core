"""Deterministic name components. Catalogs contain public resources only."""
from __future__ import annotations

import hmac
import json
import re
import unicodedata
from collections import defaultdict
from functools import cached_property
from string import ascii_uppercase

from .name_pseudonyms import INITIALS, NameCatalog, name_configuration as configuration

ALGORITHM = "meddeid.name-components.v2"
WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
_ASCII = frozenset(ascii_uppercase)
HYPHEN = re.compile(r"([-‐‑])")


def _mac(key: bytes, *parts: str) -> bytes:
    message = json.dumps([ALGORITHM, *parts], ensure_ascii=False, separators=(",", ":"))
    return hmac.digest(key, message.encode("utf-8"), "sha256")


def scope_mode(value: str) -> str:
    if value not in ("patient", "study"):
        raise ValueError("name_scope_mode must be patient or study")
    return value


def scoped_settings(settings: tuple[bytes, str], mode: str, patient_id: str | None):
    key, study = settings
    if scope_mode(mode) == "study":
        return settings
    if not isinstance(patient_id, str) or not patient_id.strip():
        raise ValueError("Patient-scoped name replacement requires a stable patient_id")
    return _mac(key, "patient-key", study, patient_id), study


def _fold_initial(letter: str) -> str:
    return unicodedata.normalize("NFKD", letter.casefold())[0].upper()


class ComponentCatalog(NameCatalog):
    """Use a common initial mapping and separate given/family name pools."""

    @cached_property
    def _family_set(self):
        return frozenset(self._normal(name) for name in self.family_names)

    @cached_property
    def _buckets(self):
        pools = {}
        dual = (name for name in self.first_names if self._normal(name) in self._family_set)
        for kind, names in (("given", self.first_names), ("family", self.family_names), ("both", dual)):
            by_letter = defaultdict(list)
            for name in names:
                if len(name) > 1 and name.isalpha() and name[0].upper() in _ASCII:
                    by_letter[name[0].upper()].append(name)
            pools[kind] = by_letter
        letters = tuple(c for c in ascii_uppercase if
                        min(len(pools[k].get(c, ())) for k in pools) >= 8)
        return pools, letters

    def _component(self, value: str, kind: str, key: bytes, scope: str) -> str | None:
        pools, letters = self._buckets

        def mapped_initial(source: str) -> str | None:
            original = _fold_initial(source)
            choices = tuple(c for c in letters if c != original)
            if not choices:
                return None
            digest = _mac(key, "initial", scope, original)
            return choices[int.from_bytes(digest[:8], "big") % len(choices)]

        if INITIALS.fullmatch(value):
            output = []
            for char in value:
                mapped = mapped_initial(char) if char.isalpha() else char
                if mapped is None:
                    return None
                output.append(mapped)
            alias = "".join(output)
        else:
            initial = mapped_initial(value[0])
            if initial is None:
                return None
            # A standalone token has no field label. Pick its pool from its
            # spelling so splitting a span cannot change that component.
            spelling = self._normal(value).replace("’", "'")
            if " " not in value:
                given = spelling in self.given_names
                family = spelling in self._family_set
                if given == family:
                    kind = "both"
                else:
                    kind = "given" if given else "family"
            bucket = pools[kind][initial]
            digest = _mac(key, "component", scope, kind, spelling)
            alias = bucket[int.from_bytes(digest[:8], "big") % len(bucket)]
        if value.isupper():
            return alias.upper()
        if value.islower():
            return alias.lower()
        return alias

    def _render_part(self, value, kind, key, scope):
        parts = []
        for segment in HYPHEN.split(value):
            if HYPHEN.fullmatch(segment):
                parts.append(segment)
                continue
            if not (WORD.fullmatch(segment) or INITIALS.fullmatch(segment)):
                return None
            alias = self._component(segment, kind, key, scope)
            if alias is None:
                return None
            parts.append(alias)
        return "".join(parts)

    def replace(self, surface: str, *, key: bytes, scope: str) -> str | None:
        key, scope = configuration(key, scope)
        surface = unicodedata.normalize("NFC", " ".join(surface.split()))
        if not surface or len(surface) > 256:
            return None
        prefix = self.prefix_pattern.match(surface) if self.prefix_pattern else None
        title = prefix[0] if prefix else ""
        body = surface[len(title):]
        ending = self.suffix_pattern.search(body) if self.suffix_pattern else None
        suffix = ending[0] if ending else ""
        body = body[:ending.start()] if ending else body
        if not body or len(body) > 200:
            return None

        def render_words(words, kind):
            aliases = []
            particles = []
            for index, word in enumerate(words):
                if (index + 1 < len(words) and not INITIALS.fullmatch(word)
                        and self._normal(word) in self.surname_particles):
                    particles.append(word)
                    continue
                alias = self._render_part(word, kind, key, scope)
                if particles and alias is not None:
                    alias = self._component(" ".join([*particles, word]), "family", key, scope)
                    particles.clear()
                if alias is None:
                    return None
                aliases.append(alias)
            return " ".join(aliases)

        reversed_order = "," in body
        if reversed_order:
            if body.count(",") != 1:
                return None
            family, given = (piece.strip() for piece in body.split(","))
            # An unrecognized credential after a full name is ambiguous.
            if len(family.split()) > 1 and re.fullmatch(r"[A-Z]{2,3}", given):
                return None
            if not family or not given:
                return None
            tokens = given.split()
        else:
            tokens = body.split()
            start = len(tokens) - 1
            while (start > 0 and not INITIALS.fullmatch(tokens[start - 1])
                   and self._normal(tokens[start - 1]) in self.surname_particles):
                start -= 1
            if len(tokens) == 1 and not title and (
                self._normal(body) in self.given_names or INITIALS.fullmatch(body)
            ):
                start = 1
            family = " ".join(tokens[start:])
            tokens = tokens[:start]

        given = render_words(tokens, "given")
        surname = render_words(family.split(), "family")
        if given is None or surname is None:
            return None
        result = (f"{surname}, {given}" if reversed_order
                  else " ".join(part for part in (given, surname) if part))
        # Never copy another source component by coincidence.
        source_words = {w.casefold() for w in re.findall(r"[^\W\d_]+", body) if len(w) > 1}
        if source_words.intersection(w.casefold() for w in re.findall(r"[^\W\d_]+", result)):
            return None
        return title + result + suffix
