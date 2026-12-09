# The exact sentence from rule R7
DISCLAIMER = (
    "This is a dated record of what both sides agreed. "
    "It is not a legal e-signature, and it does not calculate tax or interest."
)


def number_text(value) -> str:
    """50.0 becomes 50, 12.5 stays 12.5."""
    return format(value, "g")


def build_markdown(snapshot: dict, version_number: int, sha256: str) -> str:
    """Write the frozen brief as plain-language Markdown. It never calculates money, tax or interest."""
    project = snapshot["project"]
    deadline = project["deadline"]
    lines: list[str] = []

    lines.append("# " + project["name"] + " - Project brief")
    lines.append("")
    lines.append("**Version " + str(version_number) + "** - frozen on " + snapshot["frozen_at"])
    lines.append("")
    lines.append("**Approver:** " + (project["approver_name"] or "Not set"))
    lines.append("")

    # Deadline
    lines.append("## Deadline")
    if deadline["fixed"] is True:
        fixed_text = "Fixed"
    elif deadline["fixed"] is False:
        fixed_text = "Flexible"
    else:
        fixed_text = "Not set"
    lines.append("- Date: " + (deadline["date_iso"] or "Not set"))
    lines.append("- Reason: " + (deadline["reason"] or "Not set"))
    lines.append("- Fixed or flexible: " + fixed_text)
    lines.append("")

    # Included scope with the "done" checks
    lines.append("## Included in the work")
    if snapshot["included"]:
        for number, item in enumerate(snapshot["included"], start=1):
            lines.append(str(number) + ". **" + item["text"] + "**")
            if item.get("quote"):
                lines.append('   - Client\'s words: "' + item["quote"] + '"')
            if item["dod"]:
                lines.append("   - Done when:")
                for check in item["dod"]:
                    lines.append("     - [ ] " + check["criterion"])
                    if check["how_to_test"]:
                        lines.append("       - How to check: " + check["how_to_test"])
    else:
        lines.append("Nothing is included yet.")
    lines.append("")

    # Excluded and undecided
    lines.append("## Not included")
    if snapshot["excluded"]:
        for item in snapshot["excluded"]:
            lines.append("- " + item["text"])
    else:
        lines.append("None.")
    lines.append("")

    lines.append("## Not decided yet")
    if snapshot["undecided"]:
        for item in snapshot["undecided"]:
            lines.append("- " + item["text"])
    else:
        lines.append("None.")
    lines.append("")

    # Revisions
    lines.append("## Revisions")
    lines.append("- Revision rounds included: " + str(project["revisions_included"]))
    lines.append("")

    # Payment terms, only when present
    terms = project.get("payment_terms")
    if terms:
        lines.append("## Payment terms")
        if terms.get("advance_percent") is not None:
            lines.append("- Advance: " + number_text(terms["advance_percent"]) + "%")
        for milestone in terms.get("milestones") or []:
            percent = milestone.get("percent")
            suffix = " - " + number_text(percent) + "%" if percent is not None else ""
            lines.append("- Milestone: " + milestone["label"] + suffix)
        if terms.get("acceptance_window_days") is not None:
            lines.append("- Days to accept the work: " + str(terms["acceptance_window_days"]))
        if terms.get("payment_due_days") is not None:
            lines.append("- Payment due within (days): " + str(terms["payment_due_days"]))
        udyam_names = {"yes": "Yes", "no": "No", "not_sure": "Not sure"}
        if terms.get("udyam_registered") is not None:
            lines.append("- Udyam registered: " + udyam_names.get(terms["udyam_registered"], "Not sure"))
        lines.append("")

    # Disclaimer and hash
    lines.append("---")
    lines.append("")
    lines.append(DISCLAIMER)
    lines.append("")
    lines.append("Fingerprint (SHA-256): `" + sha256 + "`")
    lines.append("")
    return "\n".join(lines)