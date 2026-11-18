"""Conservatively extend selected name spans before rendering their source text."""
import unicodedata


def _word_char(char):
    return (char.isalnum() or unicodedata.category(char).startswith("M")
            or char in "_'’-‐‑\u200b\u200c\u200d")


def _edge(text, edge, limit, step, catalog, excluded):
    # Work in either direction without making a second copy of the document.
    def at(i):
        return text[i if step == 1 else i - 1]

    def in_range(i):
        return i < limit if step == 1 else i > limit

    cursor = edge
    if in_range(cursor) and _word_char(at(cursor)) and _word_char(at(cursor - step)):
        # An offset inside a word can expose a suffix, combining mark or compound.
        while in_range(cursor) and _word_char(at(cursor)):
            cursor += step
    accepted = cursor
    while in_range(cursor):
        # A dot to the left of whitespace can belong to a preceding initial.
        while in_range(cursor) and at(cursor).isspace():
            cursor += step
        if not in_range(cursor):
            break
        if at(cursor) == ",":
            cursor += step
            while in_range(cursor) and at(cursor).isspace():
                cursor += step
        has_dot = step == -1 and in_range(cursor) and at(cursor) == "."
        if has_dot:
            cursor += step
        start = cursor
        while in_range(cursor) and _word_char(at(cursor)):
            cursor += step
        if cursor == start:
            break
        token = text[min(start, cursor):max(start, cursor)]
        normalized = catalog._normal(token).replace("’", "'")
        if normalized in excluded:
            break
        folded = "".join(c for c in unicodedata.normalize("NFD", normalized)
                         if not unicodedata.combining(c))
        # Include preceding surname particles. Trailing particles need a following name.
        if normalized in catalog.surname_particles and len(token) > 1 and not has_dot:
            if step == -1:
                # A preposition before dotted initials belongs to the sentence.
                # This also applies if the detector initially marked only the surname.
                after = start
                while after < len(text) and text[after].isspace():
                    after += 1
                if after + 1 < len(text) and text[after].isupper() and text[after + 1] == ".":
                    break
                accepted = cursor
            continue
        initial = len(token) == 1 and token.isupper()
        if has_dot and not initial:
            break
        listed = any(v in catalog.given_names or v in catalog._family_set for v in (normalized, folded))
        if not initial and not (token[0].isupper() and listed):
            break
        if step == 1 and initial and in_range(cursor) and at(cursor) == ".":
            cursor += step
        accepted = cursor
    return accepted


def protect_name_boundaries(text, spans, catalog, selected_labels=None, excluded=frozenset()):
    """Respect other annotation boundaries and selectors; return fresh dicts on change."""
    result = []
    for index, span in enumerate(spans):
        label = span["label"]
        if selected_labels is not None and label not in selected_labels:
            result.append(span)
            continue
        begin, end = span["begin"], span["end"]
        left = result[-1]["end"] if result else 0
        right = spans[index + 1]["begin"] if index + 1 < len(spans) else len(text)
        start, stop = begin, end
        if label.startswith("Name:"):
            start = _edge(text, begin, left, -1, catalog, excluded)
            stop = _edge(text, end, right, 1, catalog, excluded)
        elif label not in ("Date", "Age_Birthdate"):
            # A partial name can be assigned another label, e.g. Profession.
            # Complete that alphabetic word without consuming surrounding words.
            while start > left and text[start - 1].isalpha() and text[start].isalpha():
                start -= 1
            while stop < right and text[stop - 1].isalpha() and text[stop].isalpha():
                stop += 1
        if (start, stop) != (begin, end):
            span = {**span, "begin": start, "end": stop, "text": text[start:stop]}
        result.append(span)
    return result
