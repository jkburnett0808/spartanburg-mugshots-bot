"""Render state/analytics/<latest>.json as an HTML email body (stdout)."""
import glob, html, json, sys
from datetime import datetime

path = sys.argv[1] if len(sys.argv) > 1 else sorted(glob.glob("state/analytics/20*.json"))[-1]
r = json.load(open(path))
p = r["profile"]
day = datetime.fromisoformat(r["generated"]).strftime("%A, %b %-d")

def val(x):
    return None if isinstance(x, dict) and "error" in x else x

acct = {k: val(v) for k, v in r["account_24h"].items()}
insights_ok = any(v is not None for v in acct.values())
posts = r["posts_7d"]
today = [x for x in posts if x["posted"][:10] == r["generated"][:10]]
def score(x):
    i = x["insights"]; return (val(i.get("views")) or 0) * 0 + (x["likes"] or 0) + 2 * (x["comments"] or 0) + (val(i.get("reach")) or 0) / 100
top = max(posts, key=score) if posts else None

chg = r.get("followers_change")
chg_txt = "first snapshot, change shows from tomorrow" if chg is None else (f"+{chg}" if chg >= 0 else str(chg))
rows = []
for x in posts[:10]:
    i = x["insights"]
    rows.append(f"<tr><td>{x['posted'][5:10]}</td><td>{x['type'].replace('_ALBUM','')}</td>"
                f"<td><a href='{x['permalink']}'>{html.escape(x['first_line'][:50])}</a></td>"
                f"<td align=right>{x['likes'] or 0}</td><td align=right>{x['comments'] or 0}</td>"
                f"<td align=right>{val(i.get('reach')) if val(i.get('reach')) is not None else '–'}</td>"
                f"<td align=right>{val(i.get('views')) if val(i.get('views')) is not None else '–'}</td></tr>")
kpis = [("Followers", f"{p['followers_count']}", chg_txt), ("Posts", f"{p['media_count']}", f"{len(today)} today")]
if insights_ok:
    for k, label in [("reach", "Reach (24h)"), ("views", "Views (24h)"), ("total_interactions", "Interactions (24h)"), ("profile_links_taps", "Link taps (24h)")]:
        if acct.get(k) is not None:
            kpis.append((label, f"{acct[k]}", ""))
kpi_html = "".join(f"<td style='padding:10px 14px;background:#111;color:#fff;border-radius:8px'><div style='font-size:12px;color:#aaa'>{a}</div>"
                   f"<div style='font-size:26px;font-weight:bold;color:#ffd200'>{b}</div><div style='font-size:12px;color:#ccc'>{c}</div></td><td width=8></td>" for a, b, c in kpis)
note = "" if insights_ok else ("<p style='background:#fff4cc;padding:10px;border-radius:6px'><b>Reach, views and watch time are missing.</b> "
        "The Instagram token doesn't have the insights permission yet. Once it's added, this email fills in automatically.</p>")
views = [val(x["insights"].get("views")) for x in posts if isinstance(val(x["insights"].get("views")), (int, float))]
if views:
    avg = sum(views) / len(views)
    if avg >= 1000:
        goal_html = (f"<p style='background:#d9fbe0;padding:10px;border-radius:6px'><b>🚀 Outreach time:</b> posts are averaging "
                     f"{avg:,.0f} views (goal: 1,000). Start DMing Upstate pages about collabs.</p>")
    else:
        goal_html = (f"<p><b>🎯 Collab goal:</b> {avg:,.0f} avg views per post this week, "
                     f"{1000 - avg:,.0f} to go before we start reaching out to Upstate pages.</p>")
else:
    goal_html = "<p><b>🎯 Collab goal:</b> 1,000 avg views per post (tracking starts once insights are enabled).</p>"
top_html = "" if not top else (f"<p><b>🏆 Top post this week:</b> <a href='{top['permalink']}'>{html.escape(top['first_line'][:70])}</a> "
                               f"({top['likes'] or 0} likes, {top['comments'] or 0} comments)</p>")
print(f"""<div style='font-family:Arial,sans-serif;max-width:640px'>
<h2 style='margin:0'>📊 @{p['username']} · {day}</h2>
<table cellspacing=0 style='margin:14px 0'><tr>{kpi_html}</tr></table>
{note}{goal_html}{top_html}
<h3 style='margin-bottom:6px'>Last 7 days of posts</h3>
<table cellpadding=6 cellspacing=0 style='border-collapse:collapse;font-size:13px;width:100%'>
<tr style='background:#eee'><th align=left>Date</th><th align=left>Type</th><th align=left>Post</th><th>❤️</th><th>💬</th><th>Reach</th><th>Views</th></tr>
{''.join(rows)}</table>
<p style='color:#888;font-size:12px'>Sent nightly at 9 PM by Claude. Reply in the Claude app to change what's in it.</p></div>""")
