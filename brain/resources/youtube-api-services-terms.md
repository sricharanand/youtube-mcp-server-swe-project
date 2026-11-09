---
title: YouTube API Services Developer Policies
type: resource-note
author: Thrissha Arcot
status: reviewed
created: 2026-11-09
source: https://developers.google.com/youtube/terms/developer-policies
requirements: [LEG-1, LEG-2, LEG-3, LEG-4, LEG-5, LEG-6, C-3, SEC-7, DATA-2, DATA-6]
---

# YouTube API Services Developer Policies

## Summary
The YouTube API Services Developer Policies are part of the agreement with YouTube and govern notices, consent, credentials, scopes, revocation, storage, deletion, security, and API use. Clients must request only current scopes, revoke tokens promptly when consent is revoked, delete authorised data within the required periods, protect data with industry-standard transport encryption, and obtain consent before data-changing actions. The policies also restrict audiovisual-content storage, scraping, undocumented APIs, and derived metrics.

## Key points
- The policies are a legal document and part of the Agreement with YouTube; changes are logged in the Terms of Service Revision History. ([YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies))
- Clients show a link to YouTube's Terms of Service and state in their own terms that users agree to be bound by them (III.A.1). ([YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies))
- Clients require users to agree to a privacy policy before using features. It must state that the client uses YouTube API Services, link Google's Privacy Policy, explain accessed, stored, and shared user data, and point to Google's security-settings page for revoking access (III.A.2). ([YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies))
- There is one API Project per API client, and API credentials must not be shared with third parties or embedded in open source projects (III.D.1.c-d). ([YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies))
- Clients request only scopes they currently use, do not future-proof scopes, and request scopes in context where possible (III.D.2.a). ([YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies))
- Users receive an easy way to revoke consent. When consent is revoked, the client revokes the token with Google right away and deletes authorised data as soon as possible and within 7 calendar days (III.D.2.c.i). If revocation occurs on Google's page, stored data is deleted within 30 calendar days, and clients periodically reconfirm token validity (III.D.2.c.ii). ([YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies))
- A quota extension is requested through an API Compliance Audit (III.D.3). ([YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies))
- Clients must not download, import, back up, cache, or store copies of YouTube audiovisual content without YouTube's written approval (III.E.1.a). ([YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies))
- Actions that insert, share, update, or delete data must be clearly identified and expressly consented to before they run (III.E.3.d). Visibility settings that will be set must also be clearly identified (III.E.3.f). ([YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies))
- Authorisation tokens may be stored as long as needed for the user's active consent (III.E.4.a). Other authorised data and non-authorised data may be stored for at most 30 calendar days, then deleted or refreshed (III.E.4.c-d). When a user asks to delete stored data, it must be deleted as soon as possible and within 7 calendar days; the option must make clear that data stored by YouTube is unaffected (III.E.4.g). ([YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies))
- Clients must not replace API data with independently calculated data or use API data to create new or derived metrics. Extra derived-metrics and storage allowances exist only for audited developers who apply through a quota extension request (III.E.4.h, III.L). ([YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies))
- User and API data must be protected using only industry-standard transport encryption (III.E.5). Clients must not scrape YouTube or Google applications or use undocumented APIs (III.E.6, III.D.7). ([YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies))

## How this applies to our project
- Cache entries must be deleted or refreshed within 30 days (LEG-2, DATA-2).
- Data deletion on request must occur within 7 days (LEG-3, DATA-6); signing out also revokes the token at Google (LEG-4).
- Documentation must carry the notices in III.A (LEG-6).
- The project must use one GCP project and keep credentials out of the repository (C-3, SEC-7).

## Links
- Related notes: [[srs-conventions]], [[youtube-quota-costs]], [[youtube-oauth-installed-app]]
- Issues / PRs: #16
