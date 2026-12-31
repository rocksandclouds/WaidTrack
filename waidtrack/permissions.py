"""Rechte je Revier. Rollen (in der Datenbank, änderbar) bündeln diese Schlüssel.

Lesen von Karte, Einrichtungen, Aufgaben und Wind darf jedes Mitglied eines Reviers.
Fremde Strecken sieht nur, wem sie der Besitzer freigibt – dafür gibt es bewusst kein Recht.
Ausnahme: Administratoren (users.is_admin) sehen alle Strecken, ändern können sie nur die eigene.
"""

PERMISSIONS: dict[str, str] = {
    "territory.edit": "Reviergrenzen bearbeiten",
    "facilities.edit": "Einrichtungen und No-Go-Wind bearbeiten",
    "tasks.edit": "Aufgaben anlegen, bearbeiten und löschen",
    "tasks.complete": "Aufgaben abhaken",
    "harvest.record": "eigene Strecke führen",
}

DEFAULT_ROLES: dict[str, list[str]] = {
    "Revierleiter": list(PERMISSIONS),
    "Jäger": ["tasks.edit", "tasks.complete", "harvest.record"],
    "Helfer": ["tasks.complete"],
    "Gast": [],
}
