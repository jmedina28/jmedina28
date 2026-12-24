"""Draw the path that the shadow of a vertical pole follows today in Barcelona.

The tip of the shadow follows a different curve every day, and at the same hour of every day it draws a figure of eight
through the year. That is why a shadow gives away the date and the time of a photo.
"""

from datetime import date, datetime, timedelta, timezone
from math import asin, atan2, cos, degrees, radians, sin

LATITUDE, LONGITUDE = 41.387, 2.170
# Width and height of the drawing, pixels per length of the pole, and height of the pole over the bottom edge.
SIZES = {"shadow": (830, 280, 61, 36), "shadow-narrow": (320, 206, 45, 34)}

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
    """End of the shadow, in lengths of the pole to the east and to the north. None when the sun is too low."""
    east, north, up = sun(datetime(day.year, day.month, day.day, tzinfo=timezone.utc) + timedelta(hours=hour))
    return (-east / up, -north / up) if up > 0.06 else None


def draw(day, theme, width, height, scale, base):
    c = THEMES[theme]

    def place(point):
        return width / 2 + point[0] * scale, height - base - point[1] * scale

    def path(points):
        """Lift the pen wherever the shadow leaves the drawing."""
        out, drawing = "", False
        for point in points:
            x, y = place(point) if point else (-1e9, 0)
            inside = -60 < x < width + 60 and -60 < y < height + 60
            if inside:
                out += f"{'L' if drawing else 'M'}{x:.1f} {y:.1f}"
            drawing = inside
        return out

    year = [date(day.year, 1, 1) + timedelta(days=i) for i in range(0, 366, 3)]
    months = "".join(path([tip(date(day.year, month, 21), i / 12) for i in range(36, 253)]) for month in (12, 1, 2, 3, 4, 5, 6))
    hours = "".join(path([tip(d, hour) for d in year + year[:1]]) for hour in range(3, 22))
    today = path([tip(day, i / 20) for i in range(60, 421)])
    x, y = place((0, 0))
    out = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title">'
        f'<title id="title">Path of the shadow of a pole in Barcelona on {day.day} {day:%B}, over the paths of the rest of the year</title><style>'
        f"text{{font:600 13px {SANS};fill:{c['ink']};text-anchor:middle}}.day{{font-weight:400;fill:{c['muted']}}}path{{fill:none;stroke-linejoin:round;stroke-linecap:round}}"
        f".hours{{stroke:{c['hours']};stroke-width:1.3;fill:{c['hours']};fill-opacity:.07}}.today{{stroke:{c['today']};stroke-width:2.6;stroke-dasharray:1;animation:draw 1.8s ease-out}}"
        f"circle{{fill:{c['today']};stroke:{c['paper']};stroke-width:2}}.pole{{fill:{c['ink']};stroke:none}}.hour{{animation:show .5s backwards}}"
        "@keyframes draw{from{stroke-dashoffset:1}}@keyframes show{from{opacity:0}}@media(prefers-reduced-motion:reduce){.today,.hour{animation:none}}</style>"
        '<defs><linearGradient id="fade"><stop offset="0" stop-color="#000"/><stop offset=".12" stop-color="#fff"/><stop offset=".88" stop-color="#fff"/>'
        f'<stop offset="1" stop-color="#000"/></linearGradient><mask id="edges"><rect width="{width}" height="{height}" fill="url(#fade)"/></mask></defs>'
        f'<g mask="url(#edges)"><path stroke="{c["line"]}" d="{months}"/><path class="hours" d="{hours}"/><path class="today" pathLength="1" d="{today}"/></g>'
        f'<circle class="pole" cx="{x:g}" cy="{y:g}" r="3.5"/><text class="day" x="{x:g}" y="{y + 20:g}">{day.day} {day:%b}, hours in UTC</text>'
    )
    marks = [(hour, *place(point)) for hour in range(3, 22) if (point := tip(day, hour))]
    marks = [(hour, x, y) for hour, x, y in marks if 0.05 * width < x < 0.95 * width and 24 < y < height - 6]
    labelled = 0
    for i, (hour, x, y) in enumerate(marks):
        out += f'<g class="hour" style="animation-delay:{0.3 + 1.2 * i / len(marks):.2f}s"><circle cx="{x:.1f}" cy="{y:.1f}" r="5.5"/>'
        if x - labelled >= 21:
            out += f'<text x="{x:.1f}" y="{y - 12:.1f}">{hour}</text>'
            labelled = x
        out += "</g>"
    return out + "</svg>\n"
