# Changelog

Dated notes on what changed and why, from running the review with one client during onboarding.
We stopped after that client.

## 2026-06-18
- Added the 10-contact test page: the best digest candidates first, untimed, so the operator can
  draft a first digest while the founder is still reviewing. The same day it was tightened to
  clients with a headshot and two years since the last contact, with operator-pinned contacts
  first.
- Added the per-page countdown with a pause button and a shared budget. Overruns shrink later
  pages; finishing early does not roll time forward. Time per page is stored for tuning.
- Contacts with a headshot now sort first. Faces are faster to recognise than names.
- Each row shows one "Prev:" line, the role the person held when they last wrote, instead of
  the full job history.

## 2026-06-17
- Pages grew from 50 to 100 contacts.

## 2026-06-16
- Moved from one card at a time to a list of 50 per page, built for a roster of 2,000 to 3,000
  contacts.
- The relationship type is now pre-highlighted from the pre-game tiering. The founder keeps it or
  fixes it.
- Split saving in two: a light save on every Next and the heavy work once on Submit.
- The link now expires after 14 days of inactivity instead of a fixed window, so a review spread
  over several days never loses the link mid-session.
- A wrong-LinkedIn flag with no replacement now becomes do not contact on Submit, instead of a
  delete.

## 2026-06-12
- Important, Do not contact and Wrong LinkedIn became one mutually exclusive answer. As three
  separate toggles they could contradict each other.
- A swap now returns the new person's card and replaces the row in place, with no carried answer.
- The operator preview now shows every contact, the same as the client sees, instead of a sample.

## 2026-06-10
- Shortened the access code to 6 digits and added a check so a new code can never reuse another
  client's active code.

## 2026-06-03
- First version: answers stored in their own table, an emailed numeric code instead of an email
  address in the URL, and an operator preview that plays in a sandbox copy.
