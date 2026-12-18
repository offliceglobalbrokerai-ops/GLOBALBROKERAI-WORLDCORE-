# META-2800 – Dependency Map

## Doporučené pořadí
1. **2801 Identity Core** – kanonické typy principalů a lifecycle.
2. **2802 Authentication and Session Assurance** – ověřená identita a relace.
3. **2804 Authorization and Policy Decision Engine** – oprávnění nad ověřeným principalem.
4. **2803 Federated Identity Gateway** – externí identity až po stabilním interním modelu.
5. **2805 Cryptographic Key Lifecycle** – kryptografické operace a rotace.
6. **2806 Secrets and Credential Vault Interface** – bezpečné dodávání tajemství do služeb.
7. **2808 Consent and Delegation Registry** – delegace a souhlasy navázané na identitu a policy.
8. **2807 Privacy and Data Rights Control** – účely, retence a práva subjektů.
9. **2809 Trust and Attestation Registry** – důvěra v artefakty a služby.
10. **2810 Security Audit and Threat Response** – korelace a řízená reakce napříč moduly.

## Povinné systémové závislosti
- Server-side identity/session management.
- Tenant isolation a organization membership.
- Jurisdiction registry a data-residency policy.
- Append-only audit journal.
- Verzované policy/configuration store.
- Časová synchronizace a bezpečné generování náhodných hodnot.

## Zakázané zkratky
- Nepovažovat e-mail, telefon ani externí subject za interní primární ID.
- Nepřijímat role z klientského tokenu bez ověření issueru, audience, podpisu a mapovací politiky.
- Neudělovat privilegia pouze na základě úspěšného přihlášení.
- Nezáviset na jediném externím IdP nebo vaultu pro základní provoz Free Core.
