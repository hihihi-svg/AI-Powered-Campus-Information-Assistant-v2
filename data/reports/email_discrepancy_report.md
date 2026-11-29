# MBOX Discrepancy Investigation

Expected by user: **3056**  |  Physical entries parsed: **3696**

| Measure | Count |
|---|---|
| Total physical entries | 3696 |
| Entries with Message-ID | 3696 |
| Entries without Message-ID | 0 |
| Unique Message-IDs | 3696 |
| Duplicate Message-ID groups | 0 |
| Extra entries inside duplicate groups | 0 |

## Duplicate group classification

- none

## Folder buckets (from X-Gmail-Labels)

- Other(inbox/archive/etc): 3586
- Spam: 7
- Sent: 97
- Drafts: 6

## Gmail labels

- Inbox: 3603
- Unread: 2313
- Category Forums: 2196
- Opened: 1338
- Important: 1265
- Category Updates: 962
- Category Personal: 346
- Category Promotions: 149
- Sent: 97
- Archived: 62
- Spam: 7
- Drafts: 6
- Category Purchases: 2
- Category Bills: 1
- Starred: 1

## Which interpretation matches 3,056?

| Candidate | Count | Diff vs 3056 |
|---|---|---|
| all_physical_entries | 3696 | +640 |
| unique_message_ids_plus_missing_ids | 3696 | +640 |
| unique_message_ids_only | 3696 | +640 |
| entries_excluding_Spam_and_Trash | 3689 | +633 |
| entries_excluding_Trash | 3696 | +640 |
| entries_excluding_Spam | 3689 | +633 |
| entries_excluding_Drafts | 3690 | +634 |
| unique_gmail_thread_ids | 3097 | +41 |
| unique_content_signatures | 3659 | +603 |

Date range: ['2024-10-18', '2026-11-28']

**Policy:** No email is deleted or merged. Duplicate-Message-ID entries are flagged in canonical metadata only.
