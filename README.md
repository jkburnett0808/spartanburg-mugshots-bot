# Spartanburg mugshots → Instagram

Posts each new Spartanburg County booking to **@spartanburg_mugshots** once a day,
and never posts the same booking twice.

## How it works

1. **Fetch.** The sheriff's "Bookings Search" page embeds
   `https://mugshots.spartanburgsheriff.org/bookings/`, a plain static HTML list
   (about two days of bookings, ~35/day). Each booking has a detail page
   (`/bookings/26-10521.html`) with inmate number, arrest time, agency and charges,
   and a 200×250 JPEG photo. No login, no API key, no robots.txt.
2. **Dedupe.** `state/seen.json` records every booking number already posted
   or skipped. A person re-booked within 24 hours (same inmate number) is skipped.
   Bookings older than `MAX_AGE_HOURS` (48) are skipped, so the first run doesn't dump old ones.
3. **Render.** Each booking becomes a 1080×1350 card (photo, name, booking time,
   charges, handle, "arrested, not convicted" line) in `cards/`.
4. **Publish.** The official Instagram Graph API posts each card (or carousels of
   up to 10). Instagram fetches images from a public URL, so cards are served from
   this repo's raw GitHub URL. **The repo must be public** for that (secrets stay private).
   Cards are deleted 3 days after posting.
5. **Schedule.** GitHub Actions runs daily at 9:00 AM Eastern (`.github/workflows/daily.yml`).

## Daily approval flow

- **8:00 AM ET**: GitHub Actions fetches new bookings and renders cards into the queue (nothing is posted).
- **8:30 AM ET**: a scheduled Claude task reads the queue, drafts a funny caption and
  hashtags for each post, and messages Joey in the Claude app for approval.
- Joey replies "approve all", or edits/drops specific ones.
- Claude writes the approved captions into `state/queue.json` (`"approved": true`,
  `"caption": "..."`) and starts the workflow's `publish` step around 9:00 AM.
- Anything not approved stays in the queue and is never posted on its own.
  Set the repo variable `REQUIRE_APPROVAL=false` to post automatically instead.
- Every custom caption automatically keeps the booking number, the source and the
  "arrested, not convicted" line. Jokes stay on the day and the page, never on a
  person's looks or charges.

## One-time setup

1. Instagram account must be **Professional (Business or Creator)**:
   Instagram app → Settings → Account type and tools.
2. Become a Meta developer (free): go to https://developers.facebook.com/ and
   click **Get Started** (or **Log in**) with the Facebook account that manages
   your Instagram. Accept the terms and verify your account if asked.
3. Create the app: go to https://developers.facebook.com/apps and click
   **Create App** → choose **Other** → **Next** → choose **Business** → **Next** →
   give it a name (e.g. "Mugshot Poster") → **Create app**.
4. In the app dashboard, find the **Instagram** product and click **Set up**.
5. In the left menu open **Instagram → API setup with Instagram business login**.
   Under **Generate access tokens**, click **Add account**, log in as
   spartanburg_mugshots, then click **Generate token** next to it and copy the token.
   (The token lasts 60 days; see "Token refresh".) Your Instagram user ID is
   looked up from the token automatically.
6. In the GitHub repo → Settings → Secrets and variables → Actions → New repository secret:
   - `IG_ACCESS_TOKEN` = the token
   - `IG_USER_ID` (optional; only if auto-lookup fails)
7. Actions tab → "Daily mugshot posts" → Run workflow → `mark-existing` once if
   you don't want anything currently on the site posted. Then `run` to test.

## Settings (repo Variables, all optional)

| Variable | Default | Meaning |
|---|---|---|
| `POST_MODE` | `single` | `single` = one post per person, `carousel` = up to 10 per post |
| `MAX_POSTS_PER_RUN` | `25` | Cap per day (Instagram allows ~50–100 API posts/24h; a carousel counts as 1) |
| `MAX_AGE_HOURS` | `48` | Skip bookings older than this |
| `IMAGE_SOURCE` | `card` | `original` posts the raw 200×250 photo instead (no hosting needed, low-res) |
| `HASHTAGS` | `@spartanburg_mugshots #Spartanburg …` | Caption footer |
| `CARD_HEADER` | `SPARTANBURG COUNTY BOOKING` | Red banner text |
| `IG_GRAPH_HOST` | `graph.instagram.com` | Use `graph.facebook.com` if your token came from Facebook Login |

Change the time by editing the `cron:` line (UTC).

## Token refresh

`.github/workflows/refresh-token.yml` refreshes the token monthly. It needs a
fine-grained GitHub token with **Secrets: read and write** on this repo saved as
the `GH_SECRETS_TOKEN` secret. Without it, generate a new token every ~55 days.

## Local test

```bash
pip install -r requirements.txt
python -m mugbot.main dry-run      # renders 5 cards + captions into ./out, posts nothing
python -m pytest tests
```

## Notes

- Captions say the person is arrested, not convicted, and presumed innocent.
- Never charge people to take a post down: many states restrict paid mugshot removal.
- If the sheriff's site ever blocks GitHub's servers, run `python -m mugbot.main run`
  on any always-on computer with cron instead.
