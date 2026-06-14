import argparse
import json
from pathlib import Path


def load_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def load_policy(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("forbidden_phrases", [])
    data.setdefault("required_any", [])
    return data


def check_compliance(text: str, policy: dict) -> dict:
    lower_text = text.lower()

    forbidden_hits = [
        phrase for phrase in policy["forbidden_phrases"] if phrase.lower() in lower_text
    ]

    missing_required_groups = []
    for group in policy["required_any"]:
        if not any(option.lower() in lower_text for option in group):
            missing_required_groups.append(group)

    is_compliant = not forbidden_hits and not missing_required_groups

    return {
        "is_compliant": is_compliant,
        "forbidden_hits": forbidden_hits,
        "missing_required_groups": missing_required_groups,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Simple Policy Compliance Checker")
    parser.add_argument("--policy", required=True, help="Path to policy rules JSON")
    parser.add_argument("--text", required=True, help="Path to text file to evaluate")
    args = parser.parse_args()

    policy_path = Path(args.policy)
    text_path = Path(args.text)

    policy = load_policy(policy_path)
    text = load_text(text_path)

    result = check_compliance(text, policy)

    print("Compliance Result")
    print("-----------------")
    print(f"Compliant: {result['is_compliant']}")

    if result["forbidden_hits"]:
        print("Forbidden phrases found:")
        for hit in result["forbidden_hits"]:
            print(f"- {hit}")

    if result["missing_required_groups"]:
        print("Missing required policy concepts (one from each group expected):")
        for group in result["missing_required_groups"]:
            print(f"- One of: {', '.join(group)}")


if __name__ == "__main__":
    main()
