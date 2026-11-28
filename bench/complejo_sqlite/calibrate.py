"""Check the base, reference and targeted defects against the frozen contract."""
from harness import ROOT, frozen, run_suite, write_json

MUTATIONS = {
    "stale_ack": (
        """WHERE id = ? AND state = 'running' AND token = ? AND lease_until > ?",
                (job_id, token, now)""",
        """WHERE id = ? AND state = 'running' AND (token = ? OR ? = 'ack') AND lease_until > ?",
                (job_id, token, action, now)""",
        "test_stale_ack_after_reclaim",
    ),
    "idempotency_payload": (
        'if existing["payload"] != encoded:', "if False:",
        "test_conflicting_payload_keeps_original",
    ),
    "exact_expiration": (
        "lease_until <= ?", "lease_until < ?",
        "test_expiration_is_inclusive_on_claim",
    ),
}


def recorded(run, method):
    return next(test for test in run["tests"] if test["id"].endswith("." + method))


def calibrate():
    files, ids = frozen("contract", "base", "reference", "public", "hidden")
    base_public = run_suite(files["base"], files["public"], ids["public"])
    base_hidden = run_suite(files["base"], files["hidden"], ids["hidden"])
    reference = run_suite(files["reference"], files["public"] | files["hidden"],
                          ids["public"] + ids["hidden"])
    base_complete = all(test["status"] in {"pass", "fail", "error"} for test in base_hidden["tests"])
    genuine_failure = recorded(base_hidden, "test_default_nack_backoff")["status"] == "fail"
    mutations = {}
    for name, (before, after, case) in MUTATIONS.items():
        mutant = files["reference"].copy()
        queue = mutant["queue.py"].decode("utf-8")
        # Normalize line endings before replacing a multiline fragment.
        queue = queue.replace("\r\n", "\n")
        if queue.count(before) != 1:
            raise ValueError(f"mutation {name} needs exactly one matching fragment")
        mutant["queue.py"] = queue.replace(before, after, 1).encode("utf-8")
        run = run_suite(mutant, files["hidden"], ids["hidden"])
        outcome = recorded(run, case)
        # This conflict test fails at assertRaises after the mutation, not during import.
        detected = (run["exit_code"] == 1 and not run["timed_out"]
                    and outcome["status"] == "fail"
                    and all(test["status"] in {"pass", "fail", "error"} for test in run["tests"]))
        mutations[name] = {"detected": detected, "required_test": outcome["id"], **run}

    return {
        "ok": base_public["ok"] and base_hidden["exit_code"] == 1 and not base_hidden["timed_out"]
        and base_complete and genuine_failure and base_hidden["counts"].get("pass", 0) > 0
        and reference["ok"] and all(run["detected"] for run in mutations.values()),
        "base_public": base_public,
        "base_hidden": base_hidden,
        "reference": reference,
        "mutations": mutations,
    }


def main():
    try:
        result = calibrate()
    except (OSError, ValueError) as exc:
        result = {"ok": False, "error": str(exc)}
    write_json(ROOT / "calibration.json", result)
    if "error" in result:
        print(result["error"])
    else:
        for name in ("base_public", "base_hidden", "reference"):
            print(name, result[name]["counts"])
        for name, run in result["mutations"].items():
            print(name, "detected" if run["detected"] else "undetected", run["counts"])
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
