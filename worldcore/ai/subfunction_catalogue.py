"""Canonical 1,000-entry AI Orchestrator subfunction catalogue.

Entries are planned specifications until implementation and test evidence is
attached. The catalogue does not create executable capabilities.
"""
from __future__ import annotations

from worldcore.ai.subfunction_registry import SubfunctionDefinition


_DOMAINS = [["INTAKE","Příjem požadavků",["uživatelský požadavek","hlasový vstup","textový vstup","souborový vstup","API požadavek","plánovaná úloha","událost systému","požadavek agenta","hromadný požadavek","externí webhook"]],["UNDERSTANDING","Porozumění a kontext",["záměr uživatele","kontext konverzace","uživatelský profil","pracovní prostor","jazyk a lokalizace","časový kontext","kontext souboru","doménový kontext","omezení požadavku","výstupní kritéria"]],["PLANNING","Plánování a rozklad",["plán úlohy","podúloha","závislost úlohy","pracovní postup","priorita","termín","rozpočet zdrojů","plán nástrojů","plán obnovy","plán dokončení"]],["ROUTING","Směrování a výběr",["AI provider","model AI","lokální model","vzdálený provider","specializovaný agent","plugin","nástroj","datový zdroj","výpočetní uzel","záložní trasa"]],["CONTEXT","Správa kontextu a paměti",["krátkodobá paměť","dlouhodobá paměť","pracovní kontext","dokumentový kontext","kontext znalostního grafu","kontext oprávnění","kontext organizace","kontext projektu","kontext relace","kontext auditu"]],["EXECUTION","Řízení provádění",["fronta úloh","worker","běh modelu","volání nástroje","volání pluginu","datový import","datový export","transformace dat","workflow","výstupní artefakt"]],["QUALITY","Kvalita a validace",["vstupní validace","výstupní validace","kontrola faktů","kontrola konzistence","kontrola úplnosti","kontrola formátu","kontrola relevance","hodnocení modelu","regresní sada","akceptační kritérium"]],["RESILIENCE","Spolehlivost a obnova",["timeout","opakování pokusu","lease úlohy","fencing token","zrušení úlohy","obnova po pádu","obvodový jistič","omezení rychlosti","izolace chyby","nouzové zastavení"]],["SECURITY","Bezpečnost a governance",["identita","role","oprávnění","souhlas uživatele","schvalovací požadavek","bezpečnostní politika","tajný údaj","tenant izolace","bezpečnostní událost","auditní záznam"]],["OBSERVABILITY","Monitoring a optimalizace",["metrika","log události","trace požadavku","stav provideru","stav workeru","stav fronty","spotřeba zdrojů","latence","náklad běhu","report provozu"]]]
_ACTIONS = [["detekce","Zjišťuje přítomnost a dostupnost objektu."],["registrace","Zakládá a eviduje objekt v registru."],["validace","Kontroluje strukturu, rozsah a povinné hodnoty."],["normalizace","Sjednocuje formát a kanonickou reprezentaci."],["klasifikace","Přiřazuje typ, kategorii a štítky."],["vyhodnocení","Vyhodnocuje pravidla, stav a podmínky."],["řízení","Řídí změny stavu a povolené přechody."],["monitoring","Sleduje stav, průběh a odchylky."],["obnova","Řeší bezpečnou obnovu nebo opakování."],["audit","Zaznamenává původ, výsledek a důkazní stopu."]]


def default_catalogue() -> list[SubfunctionDefinition]:
    definitions: list[SubfunctionDefinition] = []
    number = 1
    for domain_index, (key, title, resources) in enumerate(_DOMAINS, start=1):
        for resource in resources:
            for action, description in _ACTIONS:
                definitions.append(SubfunctionDefinition(
                    subfunction_id=f"ORC-{number:04d}",
                    area_id=f"ORC-{domain_index:02d}",
                    name=f"{title}: {resource} – {action}",
                    description=(
                        f"{description} Předmět řízení: {resource}. Oblast: {title}. "
                        "Jde o evidovanou specifikaci; skutečná implementace vyžaduje "
                        "samostatný kód a testy."
                    ),
                    required_permissions=(f"orchestrator.{key.lower()}.read",),
                ))
                number += 1
    if len(definitions) != 1000:
        raise RuntimeError(f"Expected 1000 subfunctions, got {len(definitions)}")
    return definitions
