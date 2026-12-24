"""Draw where the shadow of a vertical stick falls today in Barcelona, seen from above.

The tip of the shadow follows a different curve every day, and at the same hour of every day it draws a figure of eight
through the year. That is why a shadow tells the hour and the season in which a photo was taken.
"""

from datetime import date, datetime, timedelta, timezone
from math import asin, atan2, cos, degrees, radians, sin
from zoneinfo import ZoneInfo

LATITUDE, LONGITUDE = 41.387, 2.170
# Width, pixels per length of the stick, how far down the stick is, where the curves end, and whether the key takes two lines.
SIZES = {"shadow": (830, 61, 244, 282, False), "shadow-narrow": (320, 45, 200, 232, True)}
TODAY, ALL_YEAR = "the tip of the shadow today, hour by hour", "the same hour, every day of the year"

SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
THEMES = {
    "dark": {"paper": "#0d1117", "ink": "#f0f6fc", "muted": "#9198a1", "line": "#3d444d", "hours": "#4493f8", "today": "#f0883e"},
    "light": {"paper": "#ffffff", "ink": "#1f2328", "muted": "#59636e", "line": "#c4ccd4", "hours": "#0969da", "today": "#bc4c00"},
}


def sun(moment):
    """Direction of the sun (east, north, up), with the low precision formulas of the Astronomical Almanac."""
    days = (moment - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / 86400
    anomaly, mean = radians(357.529 + 0.98560028 * days), 280.459 + 0.98564736 * days
    ecliptic, tilt = radians(mean + 1.915 * sin(anomaly) + 0.020 * sin(2 * anomaly)), radians(23.439 - 0.00000036 * days)
    declination = asin(sin(tilt) * sin(ecliptic))
    ascension = degrees(atan2(cos(tilt) * sin(ecliptic), cos(ecliptic)))
    hour = moment.hour + moment.minute / 60 + moment.second / 3600
    angle, latitude = radians(15 * (hour - 12) + LONGITUDE + mean - ascension), radians(LATITUDE)
    return (
        -cos(declination) * sin(angle),
        cos(latitude) * sin(declination) - sin(latitude) * cos(declination) * cos(angle),
        sin(latitude) * sin(declination) + cos(latitude) * cos(declination) * cos(angle),
    )


def tip(day, hour):
    """End of the shadow at an hour in UTC, in lengths of the stick to the east and to the north. None when the sun is too low."""
    east, north, up = sun(datetime(day.year, day.month, day.day, tzinfo=timezone.utc) + timedelta(hours=hour))
    return (-east / up, -north / up) if up > 0.06 else None


def draw(day, theme, width, scale, stick, floor, stacked):
    c, middle, height = THEMES[theme], width / 2, floor + (46 if stacked else 26)
    ahead = datetime(day.year, day.month, day.day, 12, tzinfo=ZoneInfo("Europe/Madrid")).utcoffset() // timedelta(hours=1)

    def place(point):
        return middle + point[0] * scale, stick - point[1] * scale

    def path(points):
        """Lift the pen wherever the shadow leaves the drawing."""
        out, drawing = "", False
        for point in points:
            x, y = place(point) if point else (-1e9, 0)
            inside = -60 < x < width + 60 and -60 < y < floor + 60
            if inside:
                out += f"{'L' if drawing else 'M'}{x:.1f} {y:.1f}"
            drawing = inside
        return out

    year = [date(day.year, 1, 1) + timedelta(days=i) for i in range(0, 366, 3)]
    months = "".join(path([tip(date(day.year, month, 21), i / 12) for i in range(36, 253)]) for month in (12, 1, 2, 3, 4, 5, 6))
    hours = "".join(path([tip(d, hour) for d in year + year[:1]]) for hour in range(3, 22))
    today = path([tip(day, i / 20) for i in range(60, 421)])
    marks = [(hour, *place(point)) for hour in range(3, 22) if (point := tip(day, hour))]
    marks = [(hour, x, y) for hour, x, y in marks if 0.05 * width < x < 0.95 * width and 24 < y < floor - 14]
    casts = "".join(f"M{middle:g} {stick}L{x:.1f} {y:.1f}" for _, x, y in marks)
    out = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title">'
        f'<title id="title">Where the shadow of a stick falls in Barcelona on {day.day} {day:%B}, hour by hour, over the rest of the year</title><style>'
        f"text{{font:600 13px {SANS};fill:{c['ink']};text-anchor:middle}}.note{{font-weight:400;fill:{c['muted']}}}.key{{font-weight:400;text-anchor:start}}path{{fill:none;stroke-linejoin:round;stroke-linecap:round}}"
        f".hours{{stroke:{c['hours']};stroke-width:1.3;fill:{c['hours']};fill-opacity:.07}}.today{{stroke:{c['today']};stroke-width:2.6}}.drawn{{stroke-dasharray:1;animation:draw 1.8s ease-out}}"
        f"circle{{fill:{c['today']};stroke:{c['paper']};stroke-width:2}}.stick{{fill:{c['ink']};stroke:none}}.cast{{stroke:{c['muted']};stroke-width:3;stroke-opacity:.38}}.hour{{animation:show .5s backwards}}"
        "@keyframes draw{from{stroke-dashoffset:1}}@keyframes show{from{opacity:0}}@media(prefers-reduced-motion:reduce){.drawn,.hour{animation:none}}</style>"
        '<defs><linearGradient id="fade"><stop offset="0" stop-color="#000"/><stop offset=".12" stop-color="#fff"/><stop offset=".88" stop-color="#fff"/>'
        '<stop offset="1" stop-color="#000"/></linearGradient><linearGradient id="end" x2="0" y2="1"><stop offset=".86" stop-color="#fff"/><stop offset="1" stop-color="#000"/></linearGradient>'
        f'<mask id="sides"><rect width="{width}" height="{floor}" fill="url(#fade)"/></mask><mask id="bottom"><rect width="{width}" height="{floor}" fill="url(#end)"/></mask></defs>'
        f'<g mask="url(#bottom)"><g mask="url(#sides)"><path stroke="{c["line"]}" d="{months}"/><path class="cast" d="{casts}"/><path class="hours" d="{hours}"/><path class="today drawn" pathLength="1" d="{today}"/></g></g>'
        f'<text x="{middle:g}" y="15">Shadow of a stick in Barcelona</text><text class="note" x="{middle:g}" y="33">seen from above, {day.day} {day:%b}, local time</text>'
    )
    out += f'<circle class="stick" cx="{middle:g}" cy="{stick}" r="4"/><text class="note" x="{middle:g}" y="{stick + 19}">stick</text>'
    labelled = 0
    for i, (hour, x, y) in enumerate(marks):
        out += f'<g class="hour" style="animation-delay:{0.3 + 1.2 * i / len(marks):.2f}s"><circle cx="{x:.1f}" cy="{y:.1f}" r="5.5"/>'
        if x - labelled >= 21:
            out += f'<text x="{x:.1f}" y="{y - 12:.1f}">{hour + ahead}</text>'
            labelled = x
        out += "</g>"

    row = floor + 16
    left, right = (0, 0) if stacked else (middle - 293, middle + 45)
    below = row + 20 if stacked else row
    out += f'<path class="today" d="M{left:g} {row - 4}h26"/><circle cx="{left + 13:g}" cy="{row - 4}" r="4.5"/><text class="key" x="{left + 34:g}" y="{row}">{TODAY}</text>'
    out += f'<ellipse class="hours" cx="{right + 13:g}" cy="{below - 4}" rx="12" ry="3.5"/><text class="key" x="{right + 34:g}" y="{below}">{ALL_YEAR}</text>'
    return out + "</svg>\n"
