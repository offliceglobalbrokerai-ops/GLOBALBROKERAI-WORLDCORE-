# Complete Court Review and Appeal Coverage X

## Objective
Register every discoverable, lawfully accessible decision at every procedural level, not only first-instance judgments. A first-instance judgment, appellate judgment, cassation decision, constitutional decision, retrial decision and execution decision are distinct decision records connected to the same case/procedural graph.

The 500,000 figure is a target for unique decision entities, not a verified count. Count each actual decision once. Do not count PDF/HTML copies, OCR variants, language manifestations, procedural events or citation mentions as additional decisions.

## Procedural levels to capture

### A. First instance
- District and circuit courts; regional courts where they act as first instance.
- Municipal Court in Prague where it exercises first-instance competence.
- Specialized or historically distinct courts only for their documented period.
Capture the first-instance decision and all available orders/resolutions, not only final judgments.

### B. Ordinary appeal
- Regional courts reviewing district-court decisions.
- Municipal Court in Prague reviewing decisions within its appellate competence.
- High Courts in Prague and Olomouc reviewing decisions within their statutory competence.
- Any historical appellate court or panel as it existed in the relevant period.
Capture both the appeal filing/event (if sourced) and every appellate decision. Link the appellate decision to the exact challenged decision using appeal_of / appealed_by, with source evidence.

Possible outcomes must be recorded as the source states them: affirmed, varied, reversed, quashed, remanded, dismissed, inadmissible, withdrawn, settled, other or unknown. Do not collapse these into one generic success/failure label.

### C. Supreme and cassation review
- Supreme Court, including civil, criminal and other statutory review competences.
- Supreme Administrative Court, including cassation complaints and other statutory competences.
- Historical supreme/cassation institutions, separately identified by legal period.
Store the review application, decision, admissibility outcome and disposition separately when the source provides them. A cassation complaint is not automatically equivalent to an ordinary appeal.

### D. Constitutional review
- Constitutional Court decisions on constitutional complaints.
- Abstract and incidental review of norms.
- Competence disputes and other constitutional jurisdiction.
Link a constitutional complaint to the challenged decision or proceeding only when the source identifies it. A constitutional decision is its own decision record and does not erase the ordinary-court decision.

### E. Reopening and extraordinary remedies
Capture retrial/reopening, extraordinary appeal, supervisory review and other remedies only where the relevant procedural law allowed them in that period. Keep each remedy type and the applicable historical legal basis separate. Do not assume a remedy exists today because it existed historically, or vice versa.

### F. International and supranational review
- Court of Justice of the European Union and General Court: preliminary references, direct actions, appeals within the EU court system and decisions relevant to Czech jurisdiction.
- European Court of Human Rights: applications and judgments/decisions concerning the Czech Republic.
- UN treaty bodies and other international bodies: store in a separate adjudicative-body class; do not mislabel them as Czech courts.
Each international decision is a separate entity, linked to national proceedings only with documentary evidence.

### G. Execution and post-judgment proceedings
Record enforcement/execution events and decisions separately from the merits judgment. Enforcement officers, administrative authorities and notaries are not to be classified as courts merely because they perform public or enforcement functions. Historical state notariats and other special institutions require their own institution type and time interval.

## Appeal graph model
A case can have many decisions and many review stages. The graph must support one first-instance decision challenged by more than one remedy; several appellate decisions in one case; partial appeal of only selected claims or parties; cross-appeals and joined proceedings; quashing and remand to the same or another court; repeated proceedings after remand; cassation after appellate review; constitutional complaint while other proceedings are separately recorded; preliminary reference to the CJEU and resulting preliminary ruling; reopening after finality; and separate enforcement proceedings.

Every edge includes source trace, evidence locator, verification status, relation date if known, and decision IDs on both ends. Never infer that two decisions belong to one case solely because docket numbers or party names look similar.

## Mandatory appeal metadata
- review_stage and remedy_type;
- challenged_decision_id and challenged_scope;
- appeal_filed_date, received_date and decision_date where sourced;
- originating_court_id and reviewing_court_id;
- appeal docket number and original docket number, each preserved separately;
- parties/appellants/respondents and procedural roles, subject to anonymization;
- panel and judicial personnel with source locators;
- admissibility outcome, procedural disposition and merits outcome;
- affirmed/varied/reversed/quashed/remanded outcome;
- remand destination and later retrial decision IDs;
- finality/effect dates only where the source establishes them;
- source trace for every event and relationship.

## Critical distinctions
1. Filing an appeal is not proof it was admitted.
2. Admission is not proof the appeal succeeded on the merits.
3. Dismissal on procedural grounds is not the same as affirming the challenged decision.
4. Quashing is not the same as varying or reversing.
5. Remand is not a final determination of the underlying dispute.
6. A court may issue multiple decisions in one case and at one procedural stage.
7. A published decision may omit names or procedural events; missing information remains null/unknown.
8. Finality and enforceability are separate legal concepts and must not be inferred from publication date.
9. An appeal route catalogue describes possible statutory routes; it does not prove that a particular appeal was filed or legally admissible.
10. The system stores evidence and procedural relationships; it does not provide an automated legal ruling on whether a remedy is available or in time.

## Historical time dimension
Use the procedural law in force at the relevant time. Store filing/event date, law version and effective interval, court institutional version and competence interval, transitional provisions and source, and whether the record is a contemporary or retrospective archival description.

For the Czech lands, historical records may pass through different state systems and legal orders. Preserve the court's actual historical designation and sovereignty/jurisdiction context rather than retroactively relabelling every institution as a present-day Czech court.

## Source collection and reconciliation
Ingest first-instance and appellate records from the same official source snapshots where possible. Maintain separate official source catalogue entries for Ministry of Justice open decision data and official portal; Supreme Court; Supreme Administrative Court; Constitutional Court NALUS; historical court collections and archives; CURIA/InfoCuria; HUDOC; and documented treaty-body sources where in scope.

The Ministry of Justice procedural InfoSoud stream is a case-event source, not a full-text judgment source. Preserve that distinction.

## Coverage metrics
Publish counts by court and dated court version; first instance / ordinary appeal / cassation / constitutional / international / reopening / execution; remedy type; decision type; decision year and publication year; source and licence configuration; full text / metadata only; linked versus unlinked procedural graph; verified versus unverified; access restricted / unavailable / not digitized.

The target allocation is not evidence. Actual counts must be computed from retrieved source records, deduplicated and reconciled with source manifests.

## Status at this commit
- Appeal and review levels: specified.
- Decision schema: extended with review stage, outcome, procedural history and controlled appeal relationship types.
- Existing procedural route engine: present in repository and remains a catalogue of possible routes, not evidence that an individual appeal occurred.
- Real new appeal decisions imported in this change: 0.
- Appeal graph implementation and tests: next engineering stage.
- Complete national appeal coverage: not established.
