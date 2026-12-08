import datetime as dt, arsenal_ballot_cal as m
def item(i, venue, opens, ballot="open"):
    return {"id": i, "seo": {"slug": f"m/{i}"}, "customTypeData": {
        "metaData": {"fixtureTicketing": {"ballot": ballot, "ballotOpenDate": opens,
                     "ballotCloseDate": "2027-01-09T10:00:00Z", "ballotLink": f"https://tix/{i}"}},
        "fixtureDetails": {"fixtureDate": "2027-02-01T20:00:00Z", "venueType1": venue,
                           "venue": "Emirates Stadium" if venue == "H" else "Away", "opponent": {"clubName": "Chelsea, FC"}}}}
items = [item("a", "H", "2027-01-05T09:00:00Z"), item("b", "A", "2027-01-05T09:00:00Z"),
         item("c", "H", None), item("d", "H", "2027-01-05T09:00:00Z", "notAvailable")]
rows = list(m.ballots(items))
assert [r["id"] for r in rows] == ["a", "d"], rows  # d: status notAvailable but dated = upcoming ballot
ics = m.build_ics(rows, now=dt.datetime(2026, 12, 8, tzinfo=dt.timezone.utc))
assert ics.count("BEGIN:VEVENT") == 4 and "Chelsea\\, FC" in ics and "URL:https://tix/a" in ics
assert all(len(l.encode()) <= 75 for l in ics.split("\r\n"))
print(ics); print("OK")
