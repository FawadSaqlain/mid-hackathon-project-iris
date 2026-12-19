GENERAL_SOURCES = [
    {
        "id": "nist-sp-800-61r3",
        "title": "Incident Response Recommendations and Considerations",
        "publisher": "NIST",
        "url": "https://csrc.nist.gov/pubs/sp/800/61/r3/final",
        "section": "Incident response lifecycle",
        "text": (
            "NIST SP 800-61 Revision 3 describes incident response as part of "
            "cybersecurity risk management. Organizations should prepare, "
            "detect, respond, and recover through coordinated roles, "
            "documented procedures, evidence preservation, and continual "
            "improvement. Triage should establish scope and impact from "
            "available evidence. Containment decisions should account for "
            "business risk, preserve relevant records, and be recorded. "
            "Recovery should verify restored systems and monitor for recurrence. "
            "This is general guidance, not evidence that any action happened "
            "in a particular IRIS investigation."
        ),
    },
    {
        "id": "mitre-attack-enterprise-tactics",
        "title": "MITRE ATT&CK Enterprise Tactics",
        "publisher": "MITRE",
        "url": "https://attack.mitre.org/tactics/enterprise/",
        "section": "Enterprise tactics",
        "text": (
            "MITRE ATT&CK is a knowledge base of adversary behaviors. Tactics "
            "describe an adversary's objective, while techniques describe "
            "ways that objective may be achieved. A tactic or technique is a "
            "classification framework, not proof of adversary activity. "
            "Mapping observed events to ATT&CK requires contextual evidence "
            "and should identify uncertainty."
        ),
    },
    {
        "id": "owasp-sqli-prevention",
        "title": "SQL Injection Prevention Cheat Sheet",
        "publisher": "OWASP",
        "url": (
            "https://cheatsheetseries.owasp.org/cheatsheets/"
            "SQL_Injection_Prevention_Cheat_Sheet.html"
        ),
        "section": "Primary defenses",
        "text": (
            "SQL injection occurs when untrusted input is interpreted as part "
            "of a database command. OWASP recommends parameterized queries "
            "as the primary defense, avoiding string-built SQL, and using "
            "allow-list validation where query structure must vary. Least "
            "privilege limits the impact of a successful injection. Logs may "
            "contain indicators but do not alone prove exploitation."
        ),
    },
    {
        "id": "cisa-stopransomware-guide",
        "title": "StopRansomware Guide",
        "publisher": "CISA and partner agencies",
        "url": "https://www.cisa.gov/stopransomware/ransomware-guide",
        "section": "Preparation, response, and recovery",
        "text": (
            "CISA's StopRansomware guidance recommends maintaining offline "
            "backups, applying security updates, enabling multifactor "
            "authentication, and preparing an incident response plan. During "
            "a suspected ransomware incident, organizations should coordinate "
            "with internal responders and appropriate authorities, preserve "
            "relevant evidence, and carefully assess containment and recovery "
            "decisions. These recommendations do not establish that ransomware "
            "was present in a specific investigation."
        ),
    },
]
