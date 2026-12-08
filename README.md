# Arsenal men's home-ballot calendar

Builds `arsenal-ballots.ics` weekly (Mondays) and serves it from GitHub Pages.

Subscribe in Google Calendar: Other calendars (+) > From URL >
`https://<user>.github.io/<repo>/arsenal-ballots.ics`

Setup: repo Settings > Pages > Source: GitHub Actions. Then run the workflow once from the Actions tab.
Google refreshes subscribed calendars every ~12-24h, so changes appear within a day of Monday's build.
Uses Arsenal's unofficial fixtures API; if it changes, the job fails and the last good calendar stays live.
