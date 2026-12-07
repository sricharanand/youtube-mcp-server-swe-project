# Defect log

**Team Tapoutondis:** Thrissha Arcot (BT2024024), Thapan Komaravelly (BT2024076),
Sricharan Anand (BT2024100)

This log lists the defects found while building and testing the server, how each was fixed, and
the test that now guards it. Most were found in pull request review, before the code reached
`main`. New defects are reported with the
[defect issue template](../.github/ISSUE_TEMPLATE/defect.yml).

## Severity

| Level | Meaning |
|---|---|
| S1 | Blocks the demo, or allows a write the user did not approve |
| S2 | A feature fails or gives a wrong answer |
| S3 | Minor: a workaround exists |
| S4 | Cosmetic |

## Summary

| | S1 | S2 | S3 | S4 | Total |
|---|---|---|---|---|---|
| Fixed | 1 | 12 | 8 | 1 | 22 |
| Open | 0 | 1 | 1 | 0 | 2 |

## Fixed

Test names are relative to `tests/`.

| ID | Severity | Requirement | Defect | Found in | Fixed in | Regression test |
|---|---|---|---|---|---|---|
| D-01 | S2 | FR-1.6, FR-2.6 | A malformed link such as `http://[::1` raised a plain `ValueError`, which would reach the user as `INTERNAL_ERROR` and not `INVALID_INPUT` | Review of #116 | #116 | `unit/test_ids.py`: `test_fr_1_6_ac1_bad_video_refs_rejected`, `test_fr_2_6_bad_channel_refs_rejected` |
| D-02 | S3 | FR-1.1, FR-2.1 | Links without `https://`, `/live/` links and non-Latin channel handles were rejected | Review of #116, issue #129 | #169 | `unit/test_ids.py`: `test_fr_1_1_ac1_all_forms_give_same_id`, `test_fr_2_1_channel_forms` |
| D-03 | S2 | FR-5.6 | `shortfall_seconds` lost its sign, so a playlist that was too long was reported as too short | Review of #138 | #138 | `unit/test_playlist_solver.py`: `test_shortfall_is_signed_positive_when_short_negative_when_over` |
| D-04 | S4 | IF-UI-2 | Two formatters disagreed: `4:59` in one place and `04:59` in another | Review of the duration code | #136 | `unit/test_durations.py`: `test_the_two_duration_formatters_agree` |
| D-05 | S2 | IF-COM-3 | The sign-in listener took the first request of any kind as Google's answer, so a stray local request made sign-in fail | Review of #132 | #132 | `unit/test_auth.py`: `test_loopback_ignores_requests_that_are_not_the_redirect` |
| D-06 | S2 | IF-UI-7 | With no browser, each retry opened another listener and another sign-in link | Review of #132 | #132 | `unit/test_auth.py`: `test_a_retry_while_the_link_waits_gets_the_same_link` |
| D-07 | S3 | AUTH-3 | Cancelling a first-ever sign-in for write access gave `INSUFFICIENT_SCOPE`, not `AUTH_REQUIRED` | Review of #132 | #132 | `unit/test_auth.py`: `test_cancelling_a_first_ever_write_sign_in_is_auth_required` |
| D-08 | S3 | SEC-8 | The fixture scrubber took videos for channels and replaced video titles with "Fixture channel 1" | Review of #133 | #133 | `unit/test_cli_fixtures_scrubber.py`: `test_scrubber_keeps_video_titles` |
| D-09 | S2 | IF-UI-7 | `ytintel auth login` could not finish on a machine without a browser: it exited without printing the link | Review of #134 | #133 | `unit/test_cli_fixtures_scrubber.py`: `test_login_without_a_browser_prints_the_link_and_waits` |
| D-10 | S2 | IF-SW-7 | YouTube answers an empty search with 50 arbitrary videos and still charges for the search | Spike S4 (#29) | #131 | `integration/test_google_provider.py`: `test_a_blank_search_query_costs_nothing` |
| D-11 | S3 | FR-5.8 | The quota note gave 1,550 units for a 30-video playlist. The real cost is 1,551, with the channel check | `brain-query` evaluation BQ-1 | #135 | `unit/test_cost_model.py`: `test_create_cost_counts_the_channel_check` |
| D-12 | S2 | FR-4.3, SEC-2 | `analyse_engagement` accepted any period. The years 0001 to 9999 gave about 120,000 monthly entries | Review of #157 | #157 | `unit/test_engagement.py`: `test_the_whole_calendar_is_rejected_before_any_month_list_is_built` |
| D-13 | S2 | SEC-5 | A video or channel named like our own wording, such as "Similar Videos", made the whole call fail with `INTERNAL_ERROR` after the quota was spent | Reviews of #161 and #162 | #161, #162 | `system/test_read_tools.py`: `test_a_title_matching_our_own_wording_does_not_break_the_answer`; `system/test_analyse_engagement_tool.py`: `test_a_channel_named_like_our_wording_does_not_break_the_report` |
| D-14 | S3 | AUTH-6 | The quota summary said "0 searchs" | Review of #161 | #161 | `system/test_read_tools.py`: `test_quota_summary_uses_correct_plurals` |
| D-15 | S3 | IF-UI-6 | The error for a bad link pointed to the accepted formats "in the details", but the details did not have them | Review of #161 | #161 | `system/test_read_tools.py`: `test_a_bad_link_names_the_accepted_formats` |
| D-16 | S2 | FR-4.6 | Reads are capped at 200 likes and 200 subscriptions, but partial counts were shown as complete | Review of #162 | #162 | `system/test_analyse_engagement_tool.py`: `test_full_capped_reads_are_named_and_the_summary_says_so`; `integration/test_google_provider.py`: `test_a_short_capped_read_with_a_page_left_is_reported` |
| D-17 | S2 | FR-3.1, FR-4.1 | One playlist deleted during the read made the whole report or recommendation fail | Review of #162 | #162 | `system/test_analyse_engagement_tool.py`: `test_a_playlist_deleted_mid_read_is_skipped_and_the_rest_counted`; `integration/test_recommend.py`: `test_a_playlist_deleted_mid_read_is_skipped` |
| D-18 | S1 | IF-UI-5, BR-3 | On older clients the confirmation accepted `"yes"` or `1` in place of a real `true`, and created the playlist | Review of #165 | #165 | `system/test_create_playlist_tool.py`: `test_a_yes_that_is_not_a_real_true_writes_nothing`; `unit/test_confirmation.py`: `test_only_a_real_true_counts` |
| D-19 | S3 | IF-UI-5 | A malformed confirmation answer gave `INTERNAL_ERROR`, not `CONFIRMATION_INVALID` | Review of #165 | #165 | `system/test_create_playlist_tool.py`: `test_a_malformed_answer_is_confirmation_invalid_not_a_crash` |
| D-20 | S2 | IF-UI-5 | A client that supports only URL confirmation was sent a form it could not answer | Review of #165 | #165 | `unit/test_confirmation.py`: `test_only_form_elicitation_is_asked` |
| D-21 | S2 | IF-UI-5, SEC-5 | Quotes, line breaks or hidden characters in a title could change how the confirmation question read | Review of #165 | #165 | `unit/test_confirmation.py`: `test_the_title_cannot_reshape_the_question`, `test_format_characters_are_dropped_from_the_title` |
| D-22 | S3 | SK-2.1 | The `video-to-playlist` skill sometimes went straight to the preview and left out the video summary and the top 5 similar videos | Skill evaluation, 2026-12-07 | #179 | Skill evaluations V2P-1 and V2P-3, see [skill-evals.md](testing/skill-evals.md) |

## Open

Both were reproduced again on 2026-12-07.

| ID | Severity | Requirement | Defect | Effect and workaround | Planned fix and test |
|---|---|---|---|---|---|
| D-23 | S2 | IF-UI-6 | A missing API key or OAuth client file reaches the user as `INTERNAL_ERROR`, "Try again later" | The real cause is only in the server's log. [troubleshooting.md](troubleshooting.md) explains what to check | Map the configuration error to a message that names the missing setting, with a system test per setting |
| D-24 | S3 | SEC-2, FR-5.1 | `total_minutes` has no upper limit, and the solver's time and memory grow with it | A 600-minute request took 0.45 s and a 20,000-minute request took 2.9 s with 50 videos. Normal requests are not affected | Set a maximum in the input model, with a test at the limit and one above it |

## What the log shows

- The confirmation step (#165) had the most defects of any change, and the only S1. It was
  reviewed three times before it was merged.
- D-13 was one cause in two tools. The fix went into the shared check, not into each tool.
- D-11 and D-22 were found by evaluating the skills. No unit test would have caught them.
