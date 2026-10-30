"""Identificação de responsáveis de laboratório e permissões extra de sessão."""

RESPONSIBLE_LABO_EMPLOYMENT_LEVELS = frozenset({
    "chef_section_laboratoire",
    "chef_section_laboratoire_principal",
})

RESPONSIBLE_LABO_EMAILS = frozenset({
    "cchadeyras@guintoli.fr",
    "slhopital@guintoli.fr",
})

RESPONSIBLE_LABO_EXTRA_PERMISSIONS = ("view_etudes", "view_tools")


def _field(user, key: str) -> str:
    if user is None:
        return ""
    if isinstance(user, dict):
        value = user.get(key)
    else:
        try:
            value = user[key]
        except (KeyError, IndexError, TypeError):
            value = None
    return str(value or "").strip()


def is_responsible_labo_user(user) -> bool:
    level = _field(user, "employment_level_code").lower()
    if level in RESPONSIBLE_LABO_EMPLOYMENT_LEVELS:
        return True
    email = _field(user, "email").lower()
    return email in RESPONSIBLE_LABO_EMAILS


def with_responsible_labo_permissions(user, permissions: list[str] | None) -> list[str]:
    merged = [code for code in (permissions or []) if code]
    if not is_responsible_labo_user(user):
        return merged
    existing = set(merged)
    for extra in RESPONSIBLE_LABO_EXTRA_PERMISSIONS:
        if extra not in existing:
            merged.append(extra)
            existing.add(extra)
    return merged
