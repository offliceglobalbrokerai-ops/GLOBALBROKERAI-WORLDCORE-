"""002. OMEGA Decision Center: 500 registered, connected decision capabilities.

Each capability is individually addressable. The runtime provides tenant-scoped
execution, dependency-aware chains, durable state, and append-only evidence.
It deliberately does not auto-approve consequential decisions.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from threading import RLock
from typing import Any, Callable

MAIN_FUNCTION = "002. OMEGA Decision Center"

_GROUP_DATA = [
  [
    "Příjem a evidence rozhodnutí",
    "Příjem požadavku na rozhodnutí;Identifikace rozhodovacího požadavku;Automatická klasifikace rozhodnutí;Určení oblasti rozhodování;Určení vlastníka rozhodnutí;Určení odpovědné osoby;Registrace rozhodovacího případu;Generování ID rozhodnutí;Evidence data a času;Evidence zdroje požadavku;Evidence souvisejících dokumentů;Evidence vstupních informací;Evidence účastníků rozhodování;Evidence požadovaného výsledku;Evidence termínu rozhodnutí;Určení naléhavosti;Určení priority;Kontrola úplnosti požadavku;Detekce duplicitních požadavků;Předání případu k analýze"
  ],
  [
    "Analýza vstupních dat",
    "Sběr rozhodovacích dat;Ověření původu dat;Kontrola důvěryhodnosti zdrojů;Kontrola aktuálnosti dat;Kontrola úplnosti dat;Detekce chybných údajů;Detekce rozporných údajů;Normalizace vstupních dat;Strukturování dat;Kategorizace informací;Rozpoznání důležitých údajů;Oddělení faktů od předpokladů;Identifikace neznámých údajů;Vyhodnocení kvality dat;Výpočet spolehlivosti vstupů;Označení neověřených informací;Kontrola datových závislostí;Propojení souvisejících dat;Vytvoření datového souhrnu;Předání dat do rozhodovací analýzy"
  ],
  [
    "Identifikace problému",
    "Rozpoznání hlavního problému;Rozpoznání vedlejších problémů;Definování rozhodovací otázky;Určení příčiny problému;Analýza kořenové příčiny;Rozpoznání příznaků problému;Rozlišení příčiny a následku;Identifikace omezení;Identifikace překážek;Identifikace závislostí;Identifikace konfliktních požadavků;Určení rozsahu problému;Určení dopadu problému;Určení dotčených oblastí;Určení dotčených uživatelů;Rozpoznání opakujícího se problému;Porovnání s minulými případy;Identifikace systémových nedostatků;Vytvoření modelu problému;Potvrzení správnosti definice problému"
  ],
  [
    "Stanovení cílů rozhodnutí",
    "Definování hlavního cíle;Definování vedlejších cílů;Určení očekávaného výsledku;Stanovení měřitelných ukazatelů;Stanovení minimální přijatelné hodnoty;Stanovení cílové hodnoty;Stanovení maximální přijatelné hodnoty;Určení časového horizontu;Určení finančního limitu;Určení provozních limitů;Určení bezpečnostních požadavků;Určení kvalitativních požadavků;Určení právních omezení;Určení organizačních omezení;Stanovení priorit cílů;Rozpoznání vzájemně konfliktních cílů;Vyhodnocení dosažitelnosti cílů;Vytvoření hierarchie cílů;Validace rozhodovacích kritérií;Uzamčení schváleného zadání"
  ],
  [
    "Tvorba rozhodovacích možností",
    "Generování variant řešení;Generování alternativních postupů;Vyhledání existujících řešení;Návrh nového řešení;Návrh kombinovaného řešení;Návrh postupného řešení;Návrh nouzového řešení;Návrh minimálního řešení;Návrh rozšířeného řešení;Návrh automatizovaného řešení;Návrh manuálního řešení;Návrh hybridního řešení;Rozdělení řešení na kroky;Určení zdrojů pro jednotlivé varianty;Určení potřebných oprávnění;Určení závislostí variant;Kontrola proveditelnosti variant;Odstranění neproveditelných variant;Vytvoření seznamu kandidátních řešení;Předání variant k vyhodnocení"
  ],
  [
    "Hodnocení variant",
    "Definování hodnoticích kritérií;Přiřazení vah kritériím;Bodové hodnocení variant;Porovnání nákladů;Porovnání přínosů;Porovnání časové náročnosti;Porovnání technické náročnosti;Porovnání provozní náročnosti;Porovnání bezpečnostních dopadů;Porovnání právních dopadů;Porovnání uživatelských dopadů;Porovnání dlouhodobých přínosů;Porovnání krátkodobých přínosů;Výpočet poměru nákladů a přínosů;Výpočet efektivity variant;Výpočet skóre variant;Identifikace nejlepší varianty;Identifikace záložní varianty;Vysvětlení pořadí variant;Uložení výsledků hodnocení"
  ],
  [
    "Rizika a bezpečnost rozhodnutí",
    "Identifikace rozhodovacích rizik;Klasifikace rizik;Výpočet pravděpodobnosti rizika;Výpočet závažnosti rizika;Výpočet celkové úrovně rizika;Identifikace bezpečnostních hrozeb;Identifikace provozních hrozeb;Identifikace finančních hrozeb;Identifikace právních hrozeb;Identifikace reputačních hrozeb;Identifikace datových rizik;Identifikace rizik automatizace;Kontrola nepřijatelných rizik;Návrh preventivních opatření;Návrh ochranných opatření;Návrh nápravných opatření;Stanovení limitů rizika;Kontrola zbytkového rizika;Vytvoření rizikového profilu;Blokace nepřípustného rozhodnutí"
  ],
  [
    "Předpovědi a scénáře",
    "Vytvoření optimistického scénáře;Vytvoření realistického scénáře;Vytvoření pesimistického scénáře;Vytvoření krizového scénáře;Modelování budoucího vývoje;Predikce očekávaných výsledků;Predikce nákladů;Predikce výnosů;Predikce časového vývoje;Predikce provozních dopadů;Analýza trendů;Analýza historických výsledků;Simulace variant rozhodnutí;Simulace změny vstupních podmínek;Simulace extrémních podmínek;Analýza citlivosti;Výpočet pravděpodobnosti scénářů;Porovnání scénářů;Výběr doporučeného scénáře;Evidence předpokladů predikce"
  ],
  [
    "Finanční rozhodování",
    "Výpočet pořizovacích nákladů;Výpočet provozních nákladů;Výpočet celkových nákladů;Výpočet očekávaných výnosů;Výpočet očekávaného zisku;Výpočet návratnosti investice;Výpočet bodu zvratu;Analýza peněžních toků;Analýza rozpočtových dopadů;Kontrola dostupného rozpočtu;Kontrola finančních limitů;Porovnání investičních variant;Vyhodnocení finančního rizika;Vyhodnocení dlouhodobé udržitelnosti;Výpočet finanční rezervy;Návrh úsporných opatření;Návrh rozdělení rozpočtu;Kontrola finančních předpokladů;Vytvoření finančního doporučení;Evidence finančního rozhodnutí"
  ],
  [
    "Časové a provozní rozhodování",
    "Analýza časových omezení;Výpočet délky realizace;Určení kritické cesty;Identifikace časových závislostí;Optimalizace pořadí činností;Určení potřebných kapacit;Vyhodnocení dostupnosti zdrojů;Rozdělení provozních úkolů;Vyhodnocení zatížení systému;Návrh provozního harmonogramu;Výběr vhodného termínu;Vyhodnocení provozní připravenosti;Analýza dopadu odstávky;Plánování kontinuity provozu;Návrh záložního provozního režimu;Kontrola provozních limitů;Optimalizace využití zdrojů;Určení pořadí realizace;Vytvoření provozního doporučení;Předání rozhodnutí k autorizaci"
  ],
  [
    "Pravidla a oprávnění",
    "Kontrola rozhodovacích oprávnění;Identifikace oprávněného rozhodovatele;Kontrola role uživatele;Kontrola přístupových práv;Kontrola organizační pravomoci;Kontrola schvalovacích limitů;Kontrola interních pravidel;Kontrola systémových pravidel;Kontrola bezpečnostních politik;Kontrola právních požadavků;Kontrola souladu s předpisy;Detekce porušení pravidel;Blokace neoprávněného rozhodnutí;Vyžádání vyššího schválení;Eskalace rozhodnutí;Kontrola oddělení pravomocí;Kontrola střetu zájmů;Evidence použitých pravidel;Evidence kontrolních výsledků;Vytvoření autorizačního záznamu"
  ],
  [
    "Spolupráce a koordinace",
    "Identifikace účastníků rozhodování;Přiřazení rozhodovacích rolí;Rozdělení analytických úkolů;Koordinace odborných stanovisek;Sběr připomínek;Sběr návrhů řešení;Sběr protinávrhů;Porovnání odborných stanovisek;Identifikace neshod;Řešení konfliktních stanovisek;Vyžádání doplňujících informací;Vyžádání odborného posouzení;Předání případu specialistovi;Koordinace schvalovatelů;Řízení rozhodovací porady;Evidence hlasování;Evidence souhlasů;Evidence námitek;Vytvoření společného stanoviska;Uzavření koordinačního procesu"
  ],
  [
    "Doporučení a vysvětlení",
    "Generování rozhodovacího doporučení;Vysvětlení doporučeného řešení;Uvedení hlavních důvodů;Uvedení podpůrných důkazů;Uvedení použitých dat;Uvedení předpokladů;Uvedení nejistot;Uvedení rizik;Uvedení očekávaných přínosů;Uvedení očekávaných nákladů;Vysvětlení zamítnutých variant;Vysvětlení alternativního postupu;Vytvoření stručného souhrnu;Vytvoření podrobného zdůvodnění;Vytvoření odborného stanoviska;Vytvoření manažerského stanoviska;Vytvoření uživatelského vysvětlení;Kontrola srozumitelnosti doporučení;Kontrola podloženosti doporučení;Uložení finálního doporučení"
  ],
  [
    "Schvalování rozhodnutí",
    "Zahájení schvalovacího procesu;Určení schvalovací úrovně;Předání rozhodnutí schvalovateli;Ověření identity schvalovatele;Kontrola úplnosti schvalovacího balíčku;Zobrazení rozhodovacích podkladů;Zobrazení rizik a dopadů;Přijetí rozhodnutí;Zamítnutí rozhodnutí;Vrácení rozhodnutí k doplnění;Požadavek na nové posouzení;Podmíněné schválení;Víceúrovňové schválení;Hromadné schválení oprávněných případů;Kontrola schvalovacích lhůt;Eskalace opožděného schválení;Evidence schvalovacího stanoviska;Záznam důvodu zamítnutí;Uzavření schvalovacího procesu;Vydání schváleného rozhodnutí"
  ],
  [
    "Realizace rozhodnutí",
    "Příprava realizačního plánu;Rozdělení rozhodnutí na úkoly;Přiřazení odpovědných osob;Přiřazení potřebných zdrojů;Stanovení realizačních termínů;Kontrola připravenosti realizace;Zahájení realizace;Předání úkolů navazujícím modulům;Spuštění schválených procesů;Kontrola vstupních podmínek realizace;Sledování plnění úkolů;Evidence dokončených kroků;Evidence nedokončených kroků;Řízení realizačních změn;Řízení realizačních překážek;Eskalace zpoždění;Kontrola souladu realizace s rozhodnutím;Potvrzení dokončení realizace;Uzavření realizačního případu;Předání výsledků k vyhodnocení"
  ],
  [
    "Monitoring a kontrola výsledků",
    "Průběžné sledování výsledků;Kontrola plnění stanovených cílů;Měření dosažených hodnot;Porovnání plánu se skutečností;Kontrola finančních výsledků;Kontrola časových výsledků;Kontrola provozních výsledků;Kontrola bezpečnostních výsledků;Kontrola kvality výsledků;Detekce odchylek;Identifikace příčin odchylek;Vyhodnocení závažnosti odchylek;Upozornění na neplnění cílů;Automatická eskalace problémů;Návrh nápravných opatření;Sledování nápravných opatření;Ověření účinnosti nápravy;Vytvoření výsledkového přehledu;Uzavření monitorovacího cyklu;Předání výsledků do evidence"
  ],
  [
    "Změny a opakované rozhodování",
    "Detekce potřeby změny rozhodnutí;Příjem požadavku na změnu;Evidence důvodu změny;Analýza dopadu změny;Kontrola platnosti původních podkladů;Opětovné vyhodnocení variant;Opětovné vyhodnocení rizik;Porovnání původního a nového řešení;Návrh změněného rozhodnutí;Schválení změny;Zamítnutí změny;Pozastavení rozhodnutí;Obnovení pozastaveného rozhodnutí;Zrušení rozhodnutí;Nahrazení původního rozhodnutí;Verze rozhodovacího záznamu;Evidence historie změn;Kontrola dopadů na navazující úkoly;Informování dotčených účastníků;Uzavření změnového řízení"
  ],
  [
    "Evidence, audit a dohledatelnost",
    "Centrální evidence rozhodnutí;Evidence rozhodovacích podkladů;Evidence použitých algoritmů;Evidence použitých modelů;Evidence zdrojových dat;Evidence rozhodovacích kritérií;Evidence hodnoticích výsledků;Evidence doporučení;Evidence schválení;Evidence zamítnutí;Evidence odpovědných osob;Časová stopa rozhodnutí;Neměnný auditní záznam;Kontrola úplnosti auditní stopy;Vyhledávání historických rozhodnutí;Porovnání historických rozhodnutí;Export rozhodovací dokumentace;Generování auditního protokolu;Kontrola dohledatelnosti;Archivace rozhodovacího případu"
  ],
  [
    "Učení a zlepšování rozhodování",
    "Vyhodnocení přesnosti doporučení;Vyhodnocení úspěšnosti rozhodnutí;Porovnání očekávání se skutečností;Analýza chybných rozhodnutí;Identifikace opakujících se chyb;Identifikace úspěšných postupů;Učení z historických výsledků;Aktualizace rozhodovacích pravidel;Aktualizace hodnoticích kritérií;Návrh zlepšení rozhodovacího procesu;Testování nových metod hodnocení;Porovnání výkonnosti metod;Detekce zhoršení kvality doporučení;Kontrola změny přesnosti modelu;Ověření nových rozhodovacích pravidel;Správa znalostí rozhodovacího centra;Tvorba opakovaně použitelných postupů;Sdílení ověřených poznatků;Měření zlepšení rozhodovací výkonnosti;Evidence získaných zkušeností"
  ],
  [
    "Integrace s ostatními moduly",
    "Propojení s OMEGA Central Brain;Propojení s AI Orchestrator;Propojení s AI Workforce;Propojení s Governance Center;Propojení se Security Center;Propojení s Evidence Control Center;Propojení s Identity Management;Propojení s Access Control;Propojení s Data Intelligence;Propojení s Business OS;Propojení s Finance Management;Propojení s Project Management;Propojení s Task Management;Propojení s Resource Management;Propojení s Knowledge Base;Propojení s Document Management;Propojení s Monitoring Center;Propojení s Notification Center;Propojení s API Gateway;Kontrola funkčnosti integračních rozhraní"
  ],
  [
    "Automatizace rozhodovacích procesů",
    "Identifikace automatizovatelných rozhodnutí;Klasifikace úrovně automatizace;Kontrola podmínek automatizace;Nastavení automatických pravidel;Spouštění automatického vyhodnocení;Automatické porovnávání variant;Automatické vyhodnocování limitů;Automatická detekce výjimek;Automatické vytváření doporučení;Automatické předání ke schválení;Automatické schválení povolených úkonů;Blokace automatického rozhodnutí při riziku;Předání nejasného případu člověku;Nastavení lidského dohledu;Kontrola automatických výstupů;Evidence automaticky provedených kroků;Zastavení automatizovaného procesu;Obnovení automatizovaného procesu;Testování automatizačních pravidel;Kontrola bezpečnosti automatizace"
  ],
  [
    "Výjimky, konflikty a krizové situace",
    "Detekce nestandardního případu;Identifikace rozhodovací výjimky;Klasifikace výjimky;Vyhodnocení závažnosti výjimky;Zpracování konfliktních požadavků;Řešení protichůdných pravidel;Detekce nemožného rozhodnutí;Detekce nedostatečných informací;Pozastavení nebezpečného procesu;Aktivace krizového režimu;Aktivace nouzového rozhodovacího postupu;Vyžádání lidského zásahu;Eskalace kritického případu;Určení nouzové priority;Výběr bezpečné záložní varianty;Kontrola nouzových oprávnění;Evidence krizového rozhodnutí;Kontrola následků krizového rozhodnutí;Obnovení standardního režimu;Vyhodnocení krizového případu"
  ],
  [
    "Uživatelské rozhraní a komunikace",
    "Zobrazení rozhodovacího panelu;Zobrazení otevřených rozhodnutí;Zobrazení čekajících schválení;Zobrazení rozhodovacích priorit;Zobrazení doporučených řešení;Zobrazení porovnání variant;Zobrazení rizikového přehledu;Zobrazení finančních dopadů;Zobrazení časových dopadů;Zobrazení průběhu realizace;Vyhledávání rozhodnutí;Filtrování rozhodovacích případů;Řazení podle priority;Řazení podle stavu;Generování upozornění;Odesílání rozhodovacích oznámení;Hlasové zadání rozhodovacího požadavku;Hlasové vysvětlení výsledku;Vícejazyčné zobrazení;Přizpůsobení rozhraní uživatelské roli"
  ],
  [
    "Technická spolehlivost a ochrana",
    "Ověření integrity rozhodovacích dat;Ověření integrity rozhodovacích záznamů;Kontrola konzistence databáze;Kontrola dostupnosti rozhodovací služby;Kontrola výkonu rozhodovacího modulu;Kontrola zátěže;Řízení fronty rozhodovacích požadavků;Obnova přerušeného rozhodovacího procesu;Zálohování rozhodovacích záznamů;Obnova ze zálohy;Ochrana proti duplicitnímu zpracování;Ochrana proti neoprávněné změně;Ochrana citlivých rozhodovacích dat;Šifrování uložených záznamů;Kontrola bezpečnosti komunikace;Izolace chybných rozhodovacích úloh;Zpracování systémových chyb;Diagnostika poruch;Testování odolnosti modulu;Kontrola technické připravenosti"
  ],
  [
    "Řízení kvality a výkonnosti",
    "Měření rychlosti rozhodování;Měření přesnosti doporučení;Měření úspěšnosti rozhodnutí;Měření úplnosti rozhodovacích podkladů;Měření kvality dat;Měření účinnosti schvalování;Měření úspěšnosti realizace;Měření počtu chybných rozhodnutí;Měření počtu zamítnutých rozhodnutí;Měření počtu eskalací;Vyhodnocení dodržování termínů;Vyhodnocení nákladové efektivity;Vyhodnocení bezpečnostní spolehlivosti;Vyhodnocení uživatelské srozumitelnosti;Generování výkonnostního reportu;Generování přehledu kvality;Identifikace slabých míst;Návrh optimalizace modulu;Ověření celkové funkčnosti 500 podfunkcí;Centrální koordinace a kontrola všech 500 podfunkcí"
  ]
]

@dataclass(frozen=True)
class DecisionCapability:
    sequence: int
    subfunction_id: str
    group_number: int
    group: str
    name: str
    description: str
    capability_key: str

def build_catalog() -> tuple[DecisionCapability, ...]:
    items = []
    sequence = 1
    for group_number, (group, raw_names) in enumerate(_GROUP_DATA, start=1):
        names = raw_names.split(";")
        if len(names) != 20:
            raise RuntimeError(f"{group} must contain exactly 20 subfunctions")
        for name in names:
            items.append(DecisionCapability(
                sequence=sequence,
                subfunction_id=f"002.{sequence:03d}",
                group_number=group_number,
                group=group,
                name=name,
                description=f"{name}. Samostatná podfunkce hlavní funkce {MAIN_FUNCTION}; pracuje v tenantově odděleném rozhodovacím kontextu.",
                capability_key=f"omega.decision.{group_number:02d}.{(sequence - 1) % 20 + 1:02d}",
            ))
            sequence += 1
    if len(items) != 500 or len({x.subfunction_id for x in items}) != 500 or len({x.capability_key for x in items}) != 500:
        raise RuntimeError("OMEGA Decision Center catalog integrity check failed")
    return tuple(items)

CATALOG = build_catalog()
CATALOG_BY_ID = {item.subfunction_id: item for item in CATALOG}

class DecisionStore:
    """SQLite persistence; state is tenant-scoped and evidence is append-only."""
    def __init__(self, database_path: str):
        self.database_path = str(database_path)
        self._lock = RLock()
        self._shared_memory = self.database_path == ":memory:"
        self._connection_target = (
            f"file:omega_decision_{id(self)}?mode=memory&cache=shared"
            if self._shared_memory else self.database_path
        )
        self._anchor_connection = (
            sqlite3.connect(self._connection_target, timeout=15, uri=True)
            if self._shared_memory else None
        )
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS omega_decision_state (
                    tenant_id TEXT NOT NULL, case_id TEXT NOT NULL,
                    state_json TEXT NOT NULL, revision INTEGER NOT NULL,
                    updated_at TEXT NOT NULL, PRIMARY KEY (tenant_id, case_id)
                );
                CREATE TABLE IF NOT EXISTS omega_decision_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tenant_id TEXT NOT NULL, case_id TEXT NOT NULL,
                    subfunction_id TEXT NOT NULL, event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL, previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_omega_decision_events_tenant
                    ON omega_decision_events(tenant_id, event_id);
                CREATE TRIGGER IF NOT EXISTS omega_decision_events_no_update
                    BEFORE UPDATE ON omega_decision_events
                    BEGIN SELECT RAISE(ABORT, 'decision evidence is append-only'); END;
                CREATE TRIGGER IF NOT EXISTS omega_decision_events_no_delete
                    BEFORE DELETE ON omega_decision_events
                    BEGIN SELECT RAISE(ABORT, 'decision evidence is append-only'); END;
            """)

    def _connect(self):
        db = sqlite3.connect(self._connection_target, timeout=15, uri=self._shared_memory)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _json(value: Any) -> str:
        try:
            return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("decision payload must be JSON serializable") from exc

    @staticmethod
    def _validate_scope(tenant_id: str, case_id: str) -> None:
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError("case_id is required")

    def get(self, tenant_id: str, case_id: str) -> dict[str, Any] | None:
        self._validate_scope(tenant_id, case_id)
        tenant_id, case_id = tenant_id.strip(), case_id.strip()
        with self._lock, self._connect() as db:
            row = db.execute(
                "SELECT state_json, revision, updated_at FROM omega_decision_state WHERE tenant_id=? AND case_id=?",
                (tenant_id, case_id),
            ).fetchone()
        if row is None:
            return None
        return {"state": json.loads(row["state_json"]), "revision": row["revision"], "updated_at": row["updated_at"]}

    @staticmethod
    def _event_digest(
        previous_hash: str, tenant_id: str, case_id: str, subfunction_id: str,
        event_type: str, payload_json: str, created_at: str,
    ) -> str:
        material = json.dumps(
            [previous_hash, tenant_id, case_id, subfunction_id, event_type,
             payload_json, created_at],
            ensure_ascii=False, separators=(",", ":"), allow_nan=False,
        )
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    def apply(self, tenant_id: str, case_id: str, subfunction_id: str, patch: dict[str, Any], expected_revision: int | None = None) -> dict[str, Any]:
        self._validate_scope(tenant_id, case_id)
        tenant_id, case_id = tenant_id.strip(), case_id.strip()
        if not isinstance(subfunction_id, str) or not subfunction_id.strip():
            raise ValueError("subfunction_id is required")
        if not isinstance(patch, dict):
            raise ValueError("decision state patch must be an object")
        now = datetime.now(timezone.utc).isoformat()
        patch_json = self._json(patch)
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT state_json, revision FROM omega_decision_state WHERE tenant_id=? AND case_id=?",
                (tenant_id, case_id),
            ).fetchone()
            current = json.loads(row["state_json"]) if row else {}
            revision = int(row["revision"]) if row else 0
            if expected_revision is not None and (
                isinstance(expected_revision, bool)
                or not isinstance(expected_revision, int)
                or expected_revision < 0
            ):
                raise ValueError("expected_revision must be a non-negative integer")
            if expected_revision is not None and expected_revision != revision:
                raise ValueError(f"revision conflict: expected {expected_revision}, current {revision}")
            updated = {**current, **patch}
            next_revision = revision + 1
            state_json = self._json(updated)
            if row:
                db.execute(
                    "UPDATE omega_decision_state SET state_json=?, revision=?, updated_at=? WHERE tenant_id=? AND case_id=? AND revision=?",
                    (state_json, next_revision, now, tenant_id, case_id, revision),
                )
            else:
                db.execute(
                    "INSERT INTO omega_decision_state VALUES (?, ?, ?, ?, ?)",
                    (tenant_id, case_id, state_json, next_revision, now),
                )
            previous = db.execute(
                "SELECT event_hash FROM omega_decision_events ORDER BY event_id DESC LIMIT 1"
            ).fetchone()
            previous_hash = previous["event_hash"] if previous else "0" * 64
            event_type = "capability_executed"
            event_hash = self._event_digest(
                previous_hash, tenant_id, case_id, subfunction_id,
                event_type, patch_json, now,
            )
            db.execute(
                """INSERT INTO omega_decision_events
                   (tenant_id, case_id, subfunction_id, event_type, payload_json, previous_hash, event_hash, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (tenant_id, case_id, subfunction_id, event_type, patch_json,
                 previous_hash, event_hash, now),
            )
        return {"state": updated, "revision": next_revision, "updated_at": now}

    def verify_integrity(self) -> dict[str, Any]:
        """Verify the complete append-only event hash chain across all tenants."""
        with self._lock, self._connect() as db:
            rows = db.execute(
                """SELECT tenant_id, case_id, subfunction_id, event_type, payload_json,
                          previous_hash, event_hash, created_at
                   FROM omega_decision_events ORDER BY event_id ASC"""
            ).fetchall()
        previous_hash = "0" * 64
        for index, row in enumerate(rows, start=1):
            if row["previous_hash"] != previous_hash:
                return {"valid": False, "checked_events": index - 1,
                        "failed_event": index, "reason": "previous_hash_mismatch"}
            expected = self._event_digest(
                previous_hash, row["tenant_id"], row["case_id"],
                row["subfunction_id"], row["event_type"],
                row["payload_json"], row["created_at"],
            )
            if row["event_hash"] != expected:
                return {"valid": False, "checked_events": index - 1,
                        "failed_event": index, "reason": "event_hash_mismatch"}
            previous_hash = row["event_hash"]
        return {"valid": True, "checked_events": len(rows), "last_hash": previous_hash}

    def events(self, tenant_id: str, case_id: str, limit: int = 100) -> list[dict[str, Any]]:
        self._validate_scope(tenant_id, case_id)
        tenant_id, case_id = tenant_id.strip(), case_id.strip()
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._lock, self._connect() as db:
            rows = db.execute(
                """SELECT event_id, subfunction_id, event_type, payload_json, previous_hash, event_hash, created_at
                   FROM omega_decision_events WHERE tenant_id=? AND case_id=?
                   ORDER BY event_id DESC LIMIT ?""",
                (tenant_id, case_id, limit),
            ).fetchall()
        return [{
            "event_id": row["event_id"], "subfunction_id": row["subfunction_id"],
            "event_type": row["event_type"], "payload": json.loads(row["payload_json"]),
            "previous_hash": row["previous_hash"], "event_hash": row["event_hash"],
            "created_at": row["created_at"],
        } for row in rows]

_SENSITIVE_INPUT_MARKERS = (
    "password", "passwd", "secret", "token", "api_key", "apikey",
    "authorization", "credential", "private_key",
)


def _sanitize_input(value: Any) -> Any:
    """Remove credentials recursively before decision logic, state, or evidence sees them."""
    if isinstance(value, dict):
        sanitized = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("all decision payload object keys must be text")
            normalized = key.casefold().replace("-", "_").replace(" ", "_")
            if any(marker in normalized for marker in _SENSITIVE_INPUT_MARKERS):
                sanitized[key] = "[REDACTED]"
            elif key.startswith("_"):
                # Underscore-prefixed fields are reserved for trusted runtime assertions.
                continue
            else:
                sanitized[key] = _sanitize_input(item)
        return sanitized
    if isinstance(value, list):
        return [_sanitize_input(item) for item in value]
    return value


class OmegaDecisionCenter:
    """One runtime coordinates all 500 subfunctions through shared case state."""
    def __init__(self, database_path: str):
        self.store = DecisionStore(database_path)
        self._services: dict[str, Any] = {}
        self.handlers: dict[str, Callable[..., dict[str, Any]]] = {
            item.subfunction_id: self._bind(item) for item in CATALOG
        }

    def list_subfunctions(self, group_number: int | None = None) -> list[dict[str, Any]]:
        if group_number is not None and (
            isinstance(group_number, bool)
            or not isinstance(group_number, int)
            or not 1 <= group_number <= 25
        ):
            raise ValueError("group_number must be an integer between 1 and 25")
        return [self._definition(item) for item in CATALOG if group_number is None or item.group_number == group_number]

    @staticmethod
    def _definition(item: DecisionCapability) -> dict[str, Any]:
        return {
            "main_function": MAIN_FUNCTION, "subfunction_id": item.subfunction_id,
            "group_number": item.group_number, "group": item.group, "name": item.name,
            "description": item.description, "capability_key": item.capability_key,
        }

    def _bind(self, item: DecisionCapability) -> Callable[..., dict[str, Any]]:
        def handler(*, tenant_id: str, case_id: str, payload: dict[str, Any] | None = None,
                    expected_revision: int | None = None) -> dict[str, Any]:
            return self._execute(item, tenant_id, case_id, payload if payload is not None else {}, expected_revision)
        handler.__name__ = "execute_" + item.subfunction_id.replace(".", "_")
        return handler

    def execute(self, subfunction_id: str, *, tenant_id: str, case_id: str,
                payload: dict[str, Any] | None = None,
                expected_revision: int | None = None) -> dict[str, Any]:
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError("case_id is required")
        tenant_id, case_id = tenant_id.strip(), case_id.strip()
        if payload is None:
            payload = {}
        elif not isinstance(payload, dict):
            raise ValueError("payload must be an object")
        if len(self.store._json(payload).encode("utf-8")) > 1_000_000:
            raise ValueError("decision payload exceeds the 1 MB pre-test limit")
        if not isinstance(subfunction_id, str):
            raise ValueError("subfunction_id must be text")
        handler = self.handlers.get(subfunction_id)
        if handler is None:
            raise KeyError("Unknown OMEGA Decision Center subfunction")
        return handler(tenant_id=tenant_id, case_id=case_id, payload=payload,
                       expected_revision=expected_revision)

    def execute_chain(self, subfunction_ids: list[str], *, tenant_id: str, case_id: str,
                      payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(subfunction_ids, list) or not subfunction_ids:
            raise ValueError("subfunction_ids must be a non-empty list")
        if any(not isinstance(item, str) or not item.strip() for item in subfunction_ids):
            raise ValueError("every chain entry must be a non-empty subfunction ID")
        if len(subfunction_ids) > 500 or len(set(subfunction_ids)) != len(subfunction_ids):
            raise ValueError("chain must contain at most 500 unique subfunction IDs")
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError("case_id is required")
        unknown_ids = [item for item in subfunction_ids if item not in self.handlers]
        if unknown_ids:
            raise KeyError(f"Unknown OMEGA Decision Center subfunction: {unknown_ids[0]}")
        tenant_id, case_id = tenant_id.strip(), case_id.strip()
        if payload is None:
            context = {}
        elif isinstance(payload, dict):
            context = dict(payload)
        else:
            raise ValueError("chain payload must be an object")
        results = []
        for subfunction_id in subfunction_ids:
            result = self.execute(subfunction_id, tenant_id=tenant_id, case_id=case_id, payload=context)
            summary = {
                "subfunction_id": result["subfunction_id"],
                "status": result["status"],
                "revision": result["revision"],
                "result": result["result"],
            }
            results.append(summary)
            context = {**context, "previous_result": summary}
        return {"main_function": MAIN_FUNCTION, "tenant_id": tenant_id, "case_id": case_id,
                "executed_count": len(results), "results": results, "final_state": self.store.get(tenant_id, case_id)}

    def evaluate_options(self, *, tenant_id: str, case_id: str, subject: str,
                         options: list[dict[str, Any]], budget: float | None = None,
                         actor: str = "omega") -> dict[str, Any]:
        """Use the existing deterministic OMEGA decision engine; never authorize execution."""
        from worldcore.omega_decision import OmegaDecisionEngine
        result = OmegaDecisionEngine().evaluate(subject, options, budget=budget, actor=actor)
        saved = self.store.apply(tenant_id, case_id, "002.117",
                                 {"decision_analysis": result,
                                  "status": result["status"],
                                  "execution_authorized": False}, None)
        return {"main_function": MAIN_FUNCTION, "subfunction_id": "002.117",
                "tenant_id": tenant_id, "case_id": case_id,
                "status": result["status"], "execution_authorized": False,
                "human_decision_required": True, "revision": saved["revision"],
                "result": result}

    def prioritize_tasks(self, *, tenant_id: str, case_id: str,
                         tasks: list[dict[str, Any]]) -> dict[str, Any]:
        """Reuse OMEGA's deterministic task prioritizer and persist its audit result."""
        from worldcore.omega_decision import OmegaDecisionEngine
        result = OmegaDecisionEngine().prioritize_tasks(tasks)
        result["next_task_id"] = result["recommended_next_task_id"]
        saved = self.store.apply(tenant_id, case_id, "002.181",
                                 {"task_prioritization": result,
                                  "execution_authorized": False}, None)
        return {"main_function": MAIN_FUNCTION, "subfunction_id": "002.181",
                "tenant_id": tenant_id, "case_id": case_id,
                "revision": saved["revision"], "execution_authorized": False,
                "result": result}

    def bind_services(self, services: dict[str, Any]) -> None:
        """Bind trusted platform adapters; callers cannot self-assert their identity."""
        if not isinstance(services, dict):
            raise ValueError("services must be a mapping")
        self._services.update(services)

    def _execute(self, item: DecisionCapability, tenant_id: str, case_id: str,
                 payload: dict[str, Any], expected_revision: int | None) -> dict[str, Any]:
        from worldcore.omega_decision import OmegaDecisionEngine
        from worldcore.omega_decision_capabilities import execute_group

        current = self.store.get(tenant_id, case_id)
        state = current["state"] if current else {}
        current_revision = current["revision"] if current else 0
        effective_expected_revision = (
            expected_revision if expected_revision is not None else current_revision
        )
        working_payload = _sanitize_input(payload)
        action = working_payload.get("action", "prepare")
        if not isinstance(action, str) or not action.strip():
            raise ValueError("action must be non-empty text")
        action = action.strip()
        working_payload["action"] = action
        if item.group_number == 14 and action in {"approve", "reject", "conditional_approve"}:
            provider = self._services.get("approval_identity_provider")
            verify = getattr(provider, "verify_approval", None) if provider is not None else None
            if not callable(verify):
                raise PermissionError("a trusted approval_identity_provider is required")
            approval_case_id = working_payload.get("approval_case_id")
            if not isinstance(approval_case_id, str) or not approval_case_id.strip():
                raise PermissionError("approval_case_id is required for an approval transition")
            assertion = verify(working_payload)
            if not isinstance(assertion, dict) or assertion.get("verified") is not True:
                raise PermissionError("approval identity was not verified")
            approver = assertion.get("approver_id")
            scopes = assertion.get("scopes", [])
            required_scope = f"omega:approval:{action}"
            if (
                not isinstance(approver, str) or not approver.strip()
                or not isinstance(scopes, list) or required_scope not in scopes
                or assertion.get("approval_case_id") != approval_case_id
                or assertion.get("action") != action
            ):
                raise PermissionError(
                    "verified identity, exact approval case, action, or required scope is missing"
                )
            working_payload["_identity_verified"] = True
            working_payload["_approver_id"] = approver.strip()

        result = execute_group(item.group_number, item.sequence, item.name,
                               working_payload, state, OmegaDecisionEngine())
        if item.group_number == 18:
            result["audit_events"] = self.store.events(tenant_id, case_id, limit=500)
            result["event_count"] = len(result["audit_events"])
            result["audit_integrity"] = self.store.verify_integrity()
            result["trace_complete"] = result["audit_integrity"]["valid"]
        if item.group_number == 24 and working_payload.get("check_database"):
            integrity = self.store.verify_integrity()
            result["database_integrity"] = integrity
            result["healthy"] = result.get("healthy", False) and integrity["valid"]
        patch = {
            "last_subfunction_id": item.subfunction_id,
            "last_subfunction_name": item.name,
            "last_group": item.group,
            "last_capability_result": result,
            "status": "blocked" if result.get("blocked") else "processed",
            "execution_authorized": False,
        }
        if "approval_state" in result:
            patch["approval_state"] = result["approval_state"]
            patch["approval_case_id"] = result["approval_case_id"]
        if item.group_number == 17:
            patch["decision_version"] = result["proposed_version"]
            if result.get("requires_reapproval"):
                patch["approval_state"] = "pending"
                patch["approval_case_id"] = None
                patch["approval_invalidated_by_change"] = result.get("change_request_id")
        patch["last_input_summary"] = {
            "input_keys": sorted(working_payload.keys()),
            "input": working_payload,
        }
        saved = self.store.apply(
            tenant_id, case_id, item.subfunction_id, patch, effective_expected_revision
        )
        return {
            **self._definition(item),
            "tenant_id": tenant_id,
            "case_id": case_id,
            "status": saved["state"].get("status", "processed"),
            "revision": saved["revision"],
            "execution_authorized": False,
            "result": result,
            "state": saved["state"],
        }
