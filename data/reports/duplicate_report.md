# Duplicate Detection Report

**Generated At:** 2026-11-28T16:47:02+00:00
**Total Documents Analyzed:** 6675
**Policy:** No duplicate record is deleted. Redundant instances are flagged in metadata with pointer to primary.

## Duplicate Metrics
- **Exact Duplicate Groups:** 357
- **Total Redundant Instances in Exact Groups:** 971
- **Near-Duplicate Pairs (Jaccard >= 0.88):** 278

## Sample Exact Duplicate Groups
| Group Content Hash | Count | Document IDs Sample | Sources |
|---|---|---|---|
| `9dfdc56ab53a0765` | 2 | doc_offer_b1625d73-d9e6-4d7c-ae92-871e099fbe8c, doc_offer_d94fdbc1-f941-404a-8c9b-1e32256206c9 | placement_offers |
| `6c7d497cae6af3e8` | 2 | doc_offer_3423ff7c-bc6c-4858-a218-455df3edd339, doc_offer_60084ec6-73ff-4538-8d0c-de3f6b075ae4 | placement_offers |
| `24240b89a1e1afae` | 2 | doc_offer_bac57aa0-b536-46db-8e43-a0307fc3bdcc, doc_offer_ff6df1c5-70d1-4f16-b662-8c8f0d8ff22b | placement_offers |
| `d7f1b7cfd0223077` | 3 | doc_offer_147afb61-da03-49bd-83a3-d5ebfecfdb5b, doc_offer_4482ecf6-7161-4617-b4f6-92588e154a6d, doc_offer_ef2de64e-3f6e-4d61-a095-e4d780dd447d | placement_offers |
| `7170722b59ced44f` | 4 | doc_offer_0789104f-9adc-48f0-a61f-c308c0e21650, doc_offer_3f409426-0027-47bb-8b49-712e3b703451, doc_offer_4c72f7c1-9d45-45dc-a1c5-977b61740648 | placement_offers |
| `6c3817f72a414639` | 2 | doc_offer_2bc02f9f-73bf-4af5-834c-cb96598448a3, doc_offer_5c52a6a8-be04-4420-a686-0b69a80e921c | placement_offers |
| `a6b3955dc7ce9f4e` | 2 | doc_offer_4f15650c-60d1-4252-a171-c5a9f2e54e26, doc_offer_bef45a74-aaf9-4be2-b44b-cefb3ae67acb | placement_offers |
| `fb7410823a433b1e` | 3 | doc_offer_4235b62a-e66d-4709-9798-34f34e6941c8, doc_offer_a0d81db9-28ac-4b8a-968b-a24b7ce45c2e, doc_offer_ca440f32-b1cd-4cb2-93ec-5172456e4a37 | placement_offers |
| `f91e5cb8e4ae46ab` | 2 | doc_offer_32b16952-1814-4f2a-b4a9-4476efd7c332, doc_offer_d04798e7-f854-4b34-944b-5b774205e160 | placement_offers |
| `59d07eb155b21b2b` | 2 | doc_offer_0d4e5753-07a7-4762-b9ef-bf5dec06d3c7, doc_offer_8ba8011c-6307-4685-84ee-782a2960079f | placement_offers |

## Sample Near-Duplicate Pairs
| Document 1 | Document 2 | Source 1 | Source 2 | Similarity |
|---|---|---|---|---|
| doc_email_03643_865e763023 | doc_email_03651_df087e6645 | email | email | 0.9124 |
| doc_email_02761_c5f9d8a865 | doc_email_02762_7752aba325 | email | email | 0.8961 |
| doc_email_01340_8377ef9b12 | doc_email_01354_efe9d2d0b7 | email | email | 0.92 |
| doc_att_att_email_00436_f473444648_04 | doc_att_att_email_02159_444d8a2e6e_06 | email_attachment | email_attachment | 0.9469 |
| doc_email_00580_b641f5a57d | doc_email_01336_ccc829481e | email | email | 0.9327 |
| doc_offer_697a0421-523d-49b3-bdc6-a1c99fffbde9 | doc_offer_c363a95f-617f-48f0-88ab-7ec0e77e4d58 | placement_offers | placement_offers | 0.8837 |
| doc_att_att_email_01437_0a26930837_03 | doc_att_att_email_01454_4cd684f51a_02 | email_attachment | email_attachment | 0.9209 |
| doc_email_01532_9ea3684fa1 | doc_email_01547_195e58ad8d | email | email | 0.8974 |
| doc_att_att_email_02118_356059fa72_01 | doc_att_att_email_02279_3403de3127_01 | email_attachment | email_attachment | 0.9583 |
| doc_email_03439_4394328977 | doc_email_03543_ac7c1e5918 | email | email | 0.8956 |
