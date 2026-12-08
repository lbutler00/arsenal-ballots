#!/usr/bin/env python3
"""Build an .ics calendar of Arsenal Men's home-game ballot windows.

Each ballot becomes an event at the moment it OPENS, with the registration link
in the URL field and description. Optionally adds a "closes" event too.

Data source: the GraphQL API behind arsenal.com's fixtures page (unofficial and
undocumented, so it may change). Run weekly, e.g. Monday morning:

    CRON_TZ=Europe/London
    0 7 * * 1  python3 /path/arsenal_ballot_cal.py -o /path/arsenal-ballots.ics

Usage:
    arsenal_ballot_cal.py -o out.ics               # fetch live
    arsenal_ballot_cal.py --from-json resp.json -o out.ics   # offline / testing
"""
import argparse, datetime as dt, json, urllib.error, urllib.request
from zoneinfo import ZoneInfo

LONDON = ZoneInfo("Europe/London")

API = "https://afc-prd.graph.arsenal.com/graphql"
QUERY = """
query GetLiveReportsListByFilters($date: String = "", $competitions: String = "",
  $rangeType: MonthDay = "", $teamIds: String = "", $timeOffset: Float!) {
  getLiveReportsListByFilters(date: $date, competitions: $competitions,
    rangeType: $rangeType, teamIds: $teamIds, timeOffset: $timeOffset) {
    data { id customTypeData {
      metaData { fixtureTicketing { ballot ballotOpenDate ballotCloseDate ballotLink } }
      fixtureDetails { fixtureDate venueType1 venue opponent { name clubName } }
    } seo { slug } }
  }
}"""
USER_AGENT = "arsenal-ballot-calendar/1.0 (personal use, weekly)"


def fetch_month(first_day, team_ids="all"):
    body = json.dumps({"query": QUERY, "variables": {
        "date": first_day.isoformat(), "competitions": "", "rangeType": "month",
        "teamIds": team_ids, "timeOffset": 0}}).encode()
    req = urllib.request.Request(API, body, {"content-type": "application/json",
                                             "user-agent": USER_AGENT})
    try:
        out = json.load(urllib.request.urlopen(req, timeout=30))
    except urllib.error.HTTPError as e:
        out = json.load(e)
    if out.get("errors"):
        raise RuntimeError(out["errors"][0].get("message", out["errors"]))
    return out["data"]["getLiveReportsListByFilters"]["data"]


def fetch_all(months=8, team_ids="all"):
    today = dt.date.today().replace(day=1)
    seen = {}
    for i in range(months):
        y, m = divmod(today.month - 1 + i, 12)
        for item in fetch_month(dt.date(today.year + y, m + 1, 1), team_ids):
            seen[item["id"]] = item
    return list(seen.values())


def parse_dt(s):
    if not s:
        return None
    try:
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d.astimezone(dt.timezone.utc) if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def is_home(details):
    v = (details.get("venueType1") or "").strip().lower()
    return v in ("h", "home") or v.startswith("home") or "emirates" in (details.get("venue") or "").lower()


def log_fixtures(items):
    """Print every fixture's ticketing fields, to help debug in CI logs."""
    for it in items:
        c = it.get("customTypeData") or {}
        t = (c.get("metaData") or {}).get("fixtureTicketing") or {}
        d = c.get("fixtureDetails") or {}
        print("FIX", d.get("fixtureDate"), d.get("venueType1"), (d.get("opponent") or {}).get("clubName"),
              "| ballot:", t.get("ballot"), t.get("ballotOpenDate"), "->", t.get("ballotCloseDate"))


def ballots(items):
    """Yield dicts for home fixtures with a usable ballot window."""
    for it in items:
        c = it.get("customTypeData") or {}
        t = (c.get("metaData") or {}).get("fixtureTicketing") or {}
        d = c.get("fixtureDetails") or {}
        opens, closes = parse_dt(t.get("ballotOpenDate")), parse_dt(t.get("ballotCloseDate"))
        if not opens or not is_home(d):  # status stays "notAvailable" until a ballot opens, so rely on the dates
            continue
        opp = d.get("opponent") or {}
        slug = (it.get("seo") or {}).get("slug")
        yield {"id": it["id"], "opponent": opp.get("clubName") or opp.get("name") or "TBC",
               "match": parse_dt(d.get("fixtureDate")), "opens": opens, "closes": closes,
               "link": t.get("ballotLink") or (f"https://www.arsenal.com/{slug}" if slug else
                                               "https://www.arsenal.com/tickets/men")}


def esc(s):
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line):
    b, out = line.encode(), []
    while len(b) > 74:
        cut = 74
        while (b[cut] & 0xC0) == 0x80:
            cut -= 1
        out.append(b[:cut].decode()); b = b[cut:]
        b = b" " + b
    out.append(b.decode())
    return "\r\n".join(out)


def stamp(d):
    return d.strftime("%Y%m%dT%H%M%SZ")


def build_ics(rows, close_events=True, alert_mins=15, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//arsenal-ballot-calendar//EN",
         "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-CALNAME:Arsenal ballots (Men, home)",
         "X-WR-TIMEZONE:Europe/London", "REFRESH-INTERVAL;VALUE=DURATION:P1D",
         "X-PUBLISHED-TTL:P1D"]

    def event(uid, start, mins, title, desc, link, alarm):
        L.extend(["BEGIN:VEVENT", f"UID:{uid}@arsenal-ballot-calendar", f"DTSTAMP:{stamp(now)}",
                  f"DTSTART:{stamp(start)}", f"DTEND:{stamp(start + dt.timedelta(minutes=mins))}",
                  f"SUMMARY:{esc(title)}", f"DESCRIPTION:{esc(desc)}", f"URL:{link}",
                  f"LOCATION:{esc(link)}"])
        if alarm:
            L.extend(["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{esc(title)}",
                      f"TRIGGER:-PT{alarm}M", "END:VALARM"])
        L.append("END:VEVENT")

    for r in sorted(rows, key=lambda r: r["opens"]):
        when = f" ({r['match']:%a %d %b %Y})" if r["match"] else ""
        closes = f"\nCloses: {r['closes'].astimezone(LONDON):%a %d %b %H:%M} UK time" if r["closes"] else ""
        desc = f"Ballot registration for Arsenal v {r['opponent']}{when} is open.{closes}\nRegister: {r['link']}"
        event(f"open-{r['id']}", r["opens"], 30, f"🎟️ Ballot OPEN: Arsenal v {r['opponent']}", desc, r["link"], alert_mins)
        if close_events and r["closes"]:
            event(f"close-{r['id']}", r["closes"] - dt.timedelta(hours=3), 30,
                  f"⏰ Ballot closes in 3h: Arsenal v {r['opponent']}",
                  f"Last chance to register for Arsenal v {r['opponent']}.\nRegister: {r['link']}", r["link"], 0)
    L.append("END:VCALENDAR")
    return "\r\n".join(fold(x) for x in L) + "\r\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("-o", "--output", default="arsenal-ballots.ics")
    ap.add_argument("--from-json", help="read items from a saved API response instead of fetching")
    ap.add_argument("--months", type=int, default=8, help="months ahead to fetch (default 8)")
    ap.add_argument("--no-close-events", action="store_true")
    a = ap.parse_args()
    if a.from_json:
        j = json.load(open(a.from_json))
        items = j if isinstance(j, list) else j["data"]["getLiveReportsListByFilters"]["data"]
    else:
        items = fetch_all(a.months)
    log_fixtures(items)
    now = dt.datetime.now(dt.timezone.utc)
    rows = [r for r in ballots(items) if (r["closes"] or r["opens"]) > now]
    open(a.output, "w", newline="").write(build_ics(rows, not a.no_close_events))
    print(f"{len(items)} fixtures read, {len(rows)} home ballots -> {a.output}")


if __name__ == "__main__":
    main()
