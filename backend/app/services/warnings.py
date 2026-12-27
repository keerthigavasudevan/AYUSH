RED_RULES = (
    ("chest_pain", ("chest pain", "chest pressure"), "Possible emergency symptom reported: chest pain."),
    ("stroke_sign", ("face droop", "slurred speech", "one side weakness"), "Possible stroke warning sign reported."),
    ("breathing_difficulty", ("can't breathe", "cannot breathe", "severe breathlessness"), "Severe breathing difficulty reported."),
)

AMBER_RULES = (
    ("persistent_fever", ("fever for", "high fever"), "Persistent fever should receive clinician review."),
    ("blood_loss", ("blood in", "bleeding"), "Bleeding or blood loss should receive clinician review."),
    ("severe_pain", ("severe pain", "pain 10", "pain score 10"), "Severe pain reported."),
)


def evaluate_warning_signs(responses):
    findings = []
    for response in responses:
        text = response.original_response.casefold()
        for rule_code, phrases, message in RED_RULES:
            matched = [phrase for phrase in phrases if phrase in text]
            if matched:
                findings.append(
                    {
                        "rule_code": rule_code,
                        "severity": "red",
                        "message": message,
                        "evidence": response.original_response[:500],
                    }
                )
        for rule_code, phrases, message in AMBER_RULES:
            matched = [phrase for phrase in phrases if phrase in text]
            if matched:
                findings.append(
                    {
                        "rule_code": rule_code,
                        "severity": "amber",
                        "message": message,
                        "evidence": response.original_response[:500],
                    }
                )

    unique = {}
    for finding in findings:
        key = (finding["rule_code"], finding["evidence"])
        unique[key] = finding
    return list(unique.values())
