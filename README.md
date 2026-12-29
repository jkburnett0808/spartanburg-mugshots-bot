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
5. **Schedule.** GitHub Actions prepares drafts at about 7:27 AM and 2:27 PM Eastern; posts go out at 8:00 AM and 3:00 PM (`.github/workflows/daily.yml`).

## Daily approval flow

- **8:00 AM ET**: GitHub Actions fetches new bookings and renders cards into the queue (nothing is posted).
- **8:30 AM ET**: a scheduled Claude task reads the queue, drafts a funny caption and
  hashtags for each post, and messages Joey in the Claude app for approval.
- Joey replies "approve all", or edits/drops specific ones.
- Claude writes the approved captions into `state/queue.json` (`"approved": true`,
  `"caption": "..."`) and starts the workflow's `publish` step at 8:00 AM (and 3:00 PM).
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

## TikTok

Each daily Reel also goes to TikTok through TikTok's official Content Posting API
(`mugbot/tiktok.py`). It stays off until the three TikTok secrets below are set.

**How it posts (`TIKTOK_MODE` repo variable):**
- `inbox` (default): the Reel lands in the TikTok app as a draft. TikTok sends a
  notification; tap it, paste the caption from `state/tiktok_caption.txt`, and post.
  Works without TikTok's app audit. TikTok allows 5 unposted drafts per 24 hours.
- `direct`: posts to the profile with the caption, no tapping. TikTok keeps every
  direct post **private ("Only me")** until the app passes its Content Posting audit,
  so switch to this only after the audit is approved.

**One-time setup:**
1. Go to https://developers.tiktok.com/, log in with the TikTok account, open
   **Manage apps** and create an app (Individual developer is fine).
2. Add the products **Login Kit** and **Content Posting API**. Scopes:
   `user.info.basic`, `video.upload` (and `video.publish` for direct mode).
3. Under Login Kit, add the redirect URI
   `https://github.com/jkburnett0808/spartanburg-mugshots-bot`.
4. Either use the app's **Sandbox** (add the TikTok account as a target user), or fill
   in the app details and submit it for review to make it live.
5. GitHub repo → Settings → Secrets → Actions: add `TIKTOK_CLIENT_KEY` and
   `TIKTOK_CLIENT_SECRET` from the app page. `GH_SECRETS_TOKEN` must exist too
   (see Token refresh): it saves the TikTok token and keeps it fresh.
6. Actions → **Connect TikTok** → Run workflow with the code box empty. Open the link it
   prints, approve, and copy the `code=` value from the address bar you land on (stop
   before `&scopes` / `&state`). Run **Connect TikTok** again with that code within a few
   minutes. It saves `TIKTOK_REFRESH_TOKEN` (good for a year, renewed on every post).
7. Actions → Daily mugshot posts → `tiktok-check` to confirm, then `tiktok-post-latest`
   to send the newest Reel as a test.

Optional variable `TIKTOK_HASHTAGS` overrides the default
`#Spartanburg #SpartanburgSC #UpstateSC #SouthCarolina #mugshots`.

## Alert when the sheriff's page breaks

`watch-source.yml` checks the bookings page and saves the result in `status.json`
on the `source-status` branch. `down` = three machines in a row failed to load it (about 15 minutes); `stale` = no new
booking for 10 hours (repo variable `STALE_HOURS`). A scheduled Claude task runs a fresh check every 2
hours, 7 AM to 9 PM (`tools/check_source.sh`), and alerts Joey. GitHub's own schedule only runs every few hours.
A ready-made post for each case is in `mugbot/source_posts.py`; it only goes out after Joey approves.
