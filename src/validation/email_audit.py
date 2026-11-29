"""Audit of physical MBOX entries vs. unique Message-IDs. Read-only on extracted data; never deletes/dedups emails."""
from __future__ import annotations

import hashlib
from collections import Counter, defaultdict

from src.common import ROOT, read_json, read_jsonl, write_json, utc_now

EXT = ROOT / "data" / "extracted"


def run() -> dict:
    E = list(read_jsonl(EXT / "emails.jsonl"))
    A = {a["attachment_id"]: a for a in read_jsonl(EXT / "email_attachments.jsonl")}
    by_mid = defaultdict(list)
    no_mid = []
    for e in E:
        (by_mid[e["message_id"]] if e.get("message_id") else no_mid).append(e) if e.get("message_id") else no_mid.append(e)
    dup_groups = {m: v for m, v in by_mid.items() if len(v) > 1}

    def sig(e):
        return hashlib.sha256(("\x00".join([e.get("subject") or "", e.get("date_iso") or "", e.get("body_text") or "",
                                            "|".join(sorted(a["sha256"] for a in map(A.get, e["attachment_ids"]))) ])).encode()).hexdigest()

    classes = Counter()
    group_detail = []
    for m, v in dup_groups.items():
        raws = {x["raw_sha256"] for x in v}
        sigs = {sig(x) for x in v}
        labels = [tuple(sorted(x["gmail_labels"])) for x in v]
        gm = {x.get("gmail_thread_id") for x in v}
        if len(raws) == 1:
            c = "byte_identical_entries"
        elif len(sigs) == 1:
            c = "same_content_different_headers_or_labels"
        else:
            c = "same_message_id_different_content"
        classes[c] += 1
        group_detail.append({"message_id": m, "count": len(v), "class": c, "record_ids": [x["record_id"] for x in v],
                             "labels": [list(l) for l in labels], "gmail_thread_ids": sorted(map(str, gm)),
                             "dates": [x.get("date_iso") for x in v]})
    n = len(E)
    unique_mid = len(by_mid)
    extra = sum(len(v) - 1 for v in dup_groups.values())
    labels = Counter(l for e in E for l in e["gmail_labels"])
    labelsets_system = Counter()
    for e in E:
        L = set(e["gmail_labels"])
        labelsets_system["Spam" if "Spam" in L else "Trash" if "Trash" in L else "Drafts" if "Drafts" in L else "Sent" if "Sent" in L else "Other(inbox/archive/etc)"] += 1
    dated = sorted(e["date_iso"][:10] for e in E if e.get("date_iso"))
    gm_threads = {e["gmail_thread_id"] for e in E if e.get("gmail_thread_id")}
    unique_content = len({sig(e) for e in E})
    # which plausible filters reproduce ~3056?
    cand = {
        "all_physical_entries": n,
        "unique_message_ids_plus_missing_ids": unique_mid + len(no_mid),
        "unique_message_ids_only": unique_mid,
        "entries_excluding_Spam_and_Trash": sum(1 for e in E if not ({"Spam", "Trash"} & set(e["gmail_labels"]))),
        "entries_excluding_Trash": sum(1 for e in E if "Trash" not in e["gmail_labels"]),
        "entries_excluding_Spam": sum(1 for e in E if "Spam" not in e["gmail_labels"]),
        "entries_excluding_Drafts": sum(1 for e in E if "Drafts" not in e["gmail_labels"]),
        "unique_gmail_thread_ids": len(gm_threads),
        "unique_content_signatures": unique_content,
    }
    rep = {
        "generated_at": utc_now(), "user_expected": 3056,
        "total_physical_entries": n,
        "entries_with_message_id": n - len(no_mid), "entries_without_message_id": len(no_mid),
        "unique_message_ids": unique_mid,
        "duplicate_message_id_groups": len(dup_groups), "extra_entries_in_duplicate_groups": extra,
        "duplicate_group_classes": dict(classes),
        "gmail_label_counts": dict(labels.most_common()), "folder_buckets": dict(labelsets_system),
        "date_range": [dated[0], dated[-1]] if dated else None,
        "without_message_id_sample_ids": [e["record_id"] for e in no_mid[:10]],
        "candidate_counts_vs_expected": {k: {"count": v, "diff_from_3056": v - 3056} for k, v in cand.items()},
        "policy": "No email is deleted or merged. Duplicate-Message-ID entries are flagged in canonical metadata only.",
        "duplicate_groups": group_detail,
    }
    return rep


def to_md(r: dict) -> str:
    L = ["# MBOX Discrepancy Investigation", "", f"Expected by user: **{r['user_expected']}**  |  Physical entries parsed: **{r['total_physical_entries']}**", "",
         "| Measure | Count |", "|---|---|",
         f"| Total physical entries | {r['total_physical_entries']} |", f"| Entries with Message-ID | {r['entries_with_message_id']} |",
         f"| Entries without Message-ID | {r['entries_without_message_id']} |", f"| Unique Message-IDs | {r['unique_message_ids']} |",
         f"| Duplicate Message-ID groups | {r['duplicate_message_id_groups']} |", f"| Extra entries inside duplicate groups | {r['extra_entries_in_duplicate_groups']} |",
         "", "## Duplicate group classification", ""]
    L += [f"- {k}: {v}" for k, v in r["duplicate_group_classes"].items()] or ["- none"]
    L += ["", "## Folder buckets (from X-Gmail-Labels)", ""] + [f"- {k}: {v}" for k, v in r["folder_buckets"].items()]
    L += ["", "## Gmail labels", ""] + [f"- {k}: {v}" for k, v in list(r["gmail_label_counts"].items())[:30]]
    L += ["", "## Which interpretation matches 3,056?", "", "| Candidate | Count | Diff vs 3056 |", "|---|---|---|"]
    L += [f"| {k} | {v['count']} | {v['diff_from_3056']:+d} |" for k, v in r["candidate_counts_vs_expected"].items()]
    L += ["", f"Date range: {r['date_range']}", "", f"**Policy:** {r['policy']}", ""]
    return "\n".join(L)


if __name__ == "__main__":
    r = run()
    write_json(ROOT / "data/reports/email_discrepancy_report.json", r)
    (ROOT / "data/reports/email_discrepancy_report.md").write_text(to_md(r), encoding="utf-8")
    print(to_md(r))
