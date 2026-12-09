"""Infer substrate/process context from a full microscopy sentence.

A catalogue sentence often states substrate and defect together
("铜胎 42 微米的 pit，孔缘无隆起"). Search therefore has to read the material
out of the sentence itself; only a bare object word such as "pit" stays
unresolved and is returned for manual completion.
"""
from domain.fields import MATERIALS, PHASES, lex_tokens

# Locale -> substrate code -> surface forms used inside a sentence.
MATERIAL_WORDS = {
    "copper": ("copper", "cuivre", "铜胎", "铜"),
    "steel": ("steel", "acier", "钢胎", "钢"),
    "silver": ("silver", "argent", "银胎", "银"),
}

# Locale -> process phase code -> surface forms.
PHASE_WORDS = {
    "application": ("application", "application", "施釉", "上釉"),
    "firing": ("firing", "cuisson", "烧成", "窑烧", "烧造"),
    "cooling": ("cooling", "refroidissement", "降温", "冷却"),
}


def _surface_index(vocabulary):
    index = {}
    for code, forms in vocabulary.items():
        for form in forms:
            for token in lex_tokens(form):
                index.setdefault(token, code)
            # Han forms must also match when they appear inside a longer Han run.
            for form_han in (f for f in forms if any("㐀" <= ch <= "鿿" for ch in f)):
                index.setdefault(form_han, code)
    return index


MATERIAL_INDEX = _surface_index(MATERIAL_WORDS)
PHASE_INDEX = _surface_index(PHASE_WORDS)


def _detect(tokens, exact_index, allowed):
    found = []
    for token in tokens:
        if token in exact_index:
            code = exact_index[token]
        else:
            code = next((c for form, c in exact_index.items()
                         if any("㐀" <= ch <= "鿿" for ch in form) and form in token), None)
        if code in allowed and code not in found:
            found.append(code)
    return found[-1] if found else None


def infer_material(tokens):
    return _detect(tokens, MATERIAL_INDEX, MATERIALS)


def infer_phase(tokens):
    return _detect(tokens, PHASE_INDEX, PHASES)


def infer_context(query, fallback):
    """Resolve any 'any' context slot from words present in the query itself."""
    tokens = lex_tokens(query)
    material = fallback["material"]
    phase = fallback["phase"]
    if material == "any":
        material = infer_material(tokens) or "any"
    if phase == "any":
        phase = infer_phase(tokens) or "any"
    return {"material": material, "phase": phase, "inferred": {
        "material": material != fallback["material"], "phase": phase != fallback["phase"],
    }}
