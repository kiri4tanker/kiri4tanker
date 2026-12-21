"""Собирает SVG-плитки профиля: python scripts/build.py

Берёт активность с GitHub и данные модулей с Packagist, только стандартная библиотека.
Файлы пишутся после того, как получены все данные: при сбое остаются прежние картинки.
Портрет (assets/portrait.svg) статичный, скрипт его не трогает.
"""
import datetime as dt
import json
import random
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.sax.saxutils import escape

USER = "kiri4tanker"
MODULES = ("k4t.docs", "k4t.indexnow")
SINCE = 2020  # год регистрации на GitHub
CAREER = dt.date(2022, 6, 1)
ROOT = Path(__file__).resolve().parent.parent
NAME = (ROOT / "scripts/name.txt").read_text(encoding="utf-8").splitlines()

W, PAD = 412, 20
EM = 0.602  # самый широкий из запасных шрифтов: Menlo, DejaVu Sans Mono
FONT = "Consolas,'Cascadia Mono',Menlo,'DejaVu Sans Mono','Liberation Mono',monospace"
ICE, CYAN, BLUE, VIOLET, RED = "#96edff", "#3ddaff", "#5cacf9", "#9286ed", "#ff3954"
TEXT, DIM, FAINT = "#c9e6f2", "#7f95b2", "#2d4a63"

L = {
    "ru": {
        "months": "янв фев мар апр май июн июл авг сен окт ноя дек".split(),
        "role": "роль", "focus": "фокус", "exp": "опыт", "now": "сейчас", "lang": "языки",
        "contrib": "github", "pkg": "packagist",
        "focus_v": "1С-Битрикс, PHP, API", "now_v": "веб-студия «Решение»", "lang_v": "RU native, EN B1",
        "years": lambda n: f"{n}+ {plural(n, 'год', 'года', 'лет')}, с июня 2022",
        "contrib_v": lambda y, a: f"{y} за год, {a} всего",
        "pkg_v": lambda m, d: f"{m} {plural(m, 'модуль', 'модуля', 'модулей')}, {d} {plural(d, 'установка', 'установки', 'установок')}",
        "slogan": ("Превращаю бизнес-задачи", "в стабильные сервисы."),
        "timeline": "путь", "timeline_note": "1 символ = 1 месяц", "present": "сейчас",
        "installs": "установок", "license": "лицензия",
        "weeks": lambda n: f"{n} {plural(n, 'вклад', 'вклада', 'вкладов')}",
        "best": "пик недели", "scale": "столбец = неделя, шкала корневая", "main": "ярко: основное",
        "jobs": [
            ("reshenie", "Решение", (2026, 12), None, "Fullstack-разработчик",
             "Веб-студия ireshenie.ru. Разработка и поддержка проектов на 1С-Битрикс."),
            ("yogurtstudio", "YogurtStudio", (2024, 10), (2026, 11), "Ведущий fullstack, тимлид",
             "Сайты с нуля и поддержка, Docker-окружения для Битрикс, оптимизация серверов. Внедрял CI/CD, руководил командой, отвечал за качество релизов."),
            ("dnt", "DNT", (2022, 6), (2024, 9), "Fullstack-разработчик",
             "Сайты с нуля, настройка CI/CD и автоматизация сборки. Поддержка проектов и ускорение существующих решений."),
        ],
        "modules": {"k4t.docs": "Автоматическая документация API Битрикса на Swagger.",
                    "k4t.indexnow": "Очередь уведомлений IndexNow об изменениях страниц инфоблоков."},
        "bitrix": "1С-Битрикс", "data": "данные", "tools": "инструменты", "design": "дизайн",
    },
    "en": {
        "months": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
        "role": "role", "focus": "focus", "exp": "experience", "now": "now", "lang": "languages",
        "contrib": "github", "pkg": "packagist",
        "focus_v": "1C-Bitrix, PHP, API", "now_v": "Reshenie web studio", "lang_v": "RU native, EN B1",
        "years": lambda n: f"{n}+ years, since Jun 2022",
        "contrib_v": lambda y, a: f"{y} past year, {a} total",
        "pkg_v": lambda m, d: f"{m} modules, {d} installs",
        "slogan": ("Turning business tasks", "into stable services."),
        "timeline": "timeline", "timeline_note": "1 glyph = 1 month", "present": "now",
        "installs": "installs", "license": "license",
        "weeks": lambda n: f"{n} contribution{'' if n == 1 else 's'}",
        "best": "best week", "scale": "bar = week, square-root scale", "main": "bright: core",
        "jobs": [
            ("reshenie", "Reshenie", (2026, 12), None, "Fullstack developer",
             "Web studio, ireshenie.ru. Building and supporting 1C-Bitrix projects."),
            ("yogurtstudio", "YogurtStudio", (2024, 10), (2026, 11), "Lead fullstack, team lead",
             "Sites from scratch and support, Docker environments for Bitrix, server tuning. Introduced CI/CD, led the team, owned release quality."),
            ("dnt", "DNT", (2022, 6), (2024, 9), "Fullstack developer",
             "Sites from scratch, CI/CD setup and build automation. Project support and faster existing solutions."),
        ],
        "modules": {"k4t.docs": "Automatic Swagger documentation for Bitrix APIs.",
                    "k4t.indexnow": "IndexNow notification queue for changed Bitrix content pages."},
        "bitrix": "1C-Bitrix", "data": "data", "tools": "tools", "design": "design",
    },
}

def plural(n, one, few, many):
    if n % 10 == 1 and n % 100 != 11:
        return one
    return few if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else many


# ---------- данные

def get(url):
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "profile-readme-builder"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.read().decode("utf-8")
        except OSError:
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def contributions(query=""):
    html = get(f"https://github.com/users/{USER}/contributions{query}")
    total = re.search(r"([\d,]+)\s+contributions?\s+in\b", html)
    dates = {i: d for d, i in re.findall(r'data-date="([\d-]+)"[^>]*\bid="([^"]+)"', html)}
    tips = re.findall(r'<tool-tip[^>]*\bfor="([^"]+)"[^>]*>\s*(No|[\d,]+) contribution', html)
    days = {dt.date.fromisoformat(dates[i]): 0 if n == "No" else int(n.replace(",", "")) for i, n in tips if i in dates}
    if not total or len(days) < 360:
        raise SystemExit(f"Разметка GitHub изменилась: дней {len(days)}, итог {bool(total)}")
    return int(total[1].replace(",", "")), days


def module(name):
    meta = json.loads(get(f"https://packagist.org/packages/{USER}/{name}.json"))["package"]
    latest = json.loads(get(f"https://repo.packagist.org/p2/{USER}/{name}.json"))["packages"][f"{USER}/{name}"][0]
    php = re.search(r"\d+\.\d+", latest["require"]["php"])[0]
    return {"installs": meta["downloads"]["total"], "version": latest["version"], "php": php + "+", "license": latest["license"][0]}


# ---------- рисование

def text(x, y, s, fill=TEXT, size=14, bold=False, end=False):
    attrs = (' font-weight="700"' if bold else "") + (' text-anchor="end"' if end else "")
    return f'<text x="{x:g}" y="{y:g}" fill="{fill}" font-size="{size}"{attrs}>{escape(str(s))}</text>'


def wrap(s, size=14, width=W - 2 * PAD):
    limit, lines = int(width / (size * EM)), [""]
    for word in s.split():
        if len(lines[-1]) + len(word) + 1 > limit and lines[-1]:
            lines.append("")
        lines[-1] = f"{lines[-1]} {word}".strip()
    return lines


def paragraph(y, s, step=20):
    return "".join(text(PAD, y + i * step, line) for i, line in enumerate(wrap(s)))


def rule(y):
    glyphs = "".join("x" if i % 5 == 0 else ":" for i in range(41))
    return f'<text x="{PAD}" y="{y}" fill="{BLUE}" opacity=".45" font-size="11" textLength="{W - 2 * PAD}">{glyphs}</text>'


def tile(height, body, label, css=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" width="{W}" height="{height}" role="img">'
            f"<title>{escape(label)}</title><style>text{{font-family:{FONT};white-space:pre}}{css}"
            f"@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>"
            f'<rect width="{W}" height="{height}" fill="#000"/>{body}</svg>\n')


def info(t, year, total, mods, today):
    out = []
    for y, line in enumerate(NAME):
        for ch, fill in (("0", (ICE, "#7be6ff", CYAN, "#45c4fc", BLUE)[y * 5 // len(NAME)]), (":", VIOLET)):
            xs = [i for i, c in enumerate(line) if c == ch]
            if xs:
                pos = " ".join(f"{PAD + i * 4.22:.1f}" for i in xs)
                out.append(f'<text x="{pos}" y="{34 + y * 7}" fill="{fill}" font-size="7.7" font-weight="700">{ch * len(xs)}</text>')
    worked = today.year - CAREER.year - ((today.month, today.day) < (CAREER.month, CAREER.day))
    rows = [(t["role"], "Fullstack Developer"), (t["focus"], t["focus_v"]), (t["exp"], t["years"](worked)),
            (t["now"], t["now_v"]), (t["lang"], t["lang_v"]), None,
            (t["contrib"], t["contrib_v"](year, total)),
            (t["pkg"], t["pkg_v"](len(mods), sum(m["installs"] for m in mods.values())))]
    y = 156
    for row in rows:
        if row:
            out.append(text(PAD, y, row[0], VIOLET) + text(PAD + 100, y, row[1]))
        y += 24 if row else 8
    out += [text(PAD, y + 12, t["slogan"][0], CYAN, 15), text(PAD, y + 33, t["slogan"][1], CYAN, 15)]
    out += [text(PAD + i * 28, 394, "000", c, 14, True) for i, c in enumerate(("#4a3f8f", VIOLET, BLUE, CYAN, ICE, RED))]
    return tile(412, "".join(out), f"{USER}: Fullstack Developer")


def link(key, value):
    return tile(48, text(PAD, 29, ">", RED, 14, True) + text(PAD + 18, 29, key, VIOLET) + text(W - PAD, 29, value, CYAN, 14, end=True), f"{key}: {value}")


def index(ym):
    return ym[0] * 12 + ym[1] - 1


def period(t, start, end):
    fmt = lambda ym: f"{t['months'][ym[1] - 1]} {ym[0]}"
    return f"{fmt(start)} - {fmt(end) if end else t['present']}"


def timeline(t, today):
    first, last = index((CAREER.year, CAREER.month)), index((today.year, today.month))
    pitch = (W - 2 * PAD) / (last - first + 1)
    out = [text(PAD, 34, t["timeline"], ICE, 16, True), text(W - PAD, 34, t["timeline_note"], DIM, 12, end=True)]
    styles = {"dnt": (VIOLET, ":"), "yogurtstudio": (BLUE, "x"), "reshenie": (RED, "0")}
    for row, (key, name, start, end, *_ ) in enumerate(reversed(t["jobs"])):
        a, b = index(start) - first, (index(end) if end else last) - first
        fill, ch = styles[key]
        y, x = 70 + row * 42, PAD + a * pitch
        fits = x + len(name) * 14 * EM < W - PAD
        out.append(text(x if fits else W - PAD, y, name, TEXT, 14, end=not fits))
        pos = " ".join(f"{PAD + i * pitch:.1f}" for i in range(a, b + 1))
        out.append(f'<text x="{pos}" y="{y + 16}" fill="{fill}" font-size="12" font-weight="700">{ch * (b - a + 1)}</text>')
    for year in range(CAREER.year + 1, today.year + 1):
        x = PAD + (index((year, 1)) - first) * pitch
        out.append(f'<text x="{x:.1f}" y="188" fill="{FAINT}" font-size="12">|</text>' + text(round(x + 9, 1), 188, year, DIM, 12))
    return tile(204, "".join(out), "; ".join(f"{j[1]}: {period(t, j[2], j[3])}" for j in t["jobs"]))


def job(t, j):
    _, name, start, end, role, about = j
    body = (text(PAD, 34, name, ICE, 17, True) + text(W - PAD, 34, period(t, start, end), RED if end is None else VIOLET, 12, end=True)
            + text(PAD, 60, role, CYAN) + paragraph(88, about) + rule(192))
    return tile(204, body, f"{name}, {period(t, start, end)}. {role}. {about}")


def package(t, name, m):
    body = text(PAD, 34, name, ICE, 17, True) + text(W - PAD, 34, m["version"], CYAN, 14, end=True) + paragraph(62, t["modules"][name])
    for i, (k, v) in enumerate(((t["installs"], m["installs"]), ("php", m["php"]), (t["license"], m["license"]))):
        body += text(PAD + i * 130, 114, k, VIOLET, 12) + text(PAD + i * 130, 134, v, TEXT, 15)
    body += text(PAD, 164, "$", RED, 13, True) + text(PAD + 16, 164, f"composer require {USER}/{name}", CYAN, 13) + rule(184)
    return tile(196, body, f"{name} {m['version']}. {t['modules'][name]}")


def stack(t, groups, note=""):
    out, y = [text(W - PAD, 26, note, DIM, 12, end=True)] if note else [], 26
    for title, items in groups:
        out.append(text(PAD, y, "|--", FAINT) + text(PAD + 32, y, title, VIOLET))
        x, y = PAD + 32, y + 21
        for item in items:
            core, item = item.startswith("*"), item.lstrip("*")
            width = len(item) * 14 * EM
            if x + width > W - PAD:
                x, y = PAD + 32, y + 21
            out.append(text(round(x, 1), y, item, CYAN if core else "#8aa3b8", 14, core))
            x += width + 14
        y += 30
    label = "; ".join(f"{g}: {', '.join(i.lstrip('*') for i in items)}" for g, items in groups)
    return y, "".join(out), label


def spectrum(t, weeks, peak, note, rnd):
    pitch, base = (W - 2 * PAD) / 27, 190
    total = sum(n for _, n in weeks)
    out, month = [], None
    for i, (day, n) in enumerate(weeks):
        x = PAD + pitch * (i + 0.5)
        height = max(1, round(11 * (n / peak) ** 0.5)) if n else 0
        bar = ""
        for j in range(height):
            fill, ch = (ICE, "+") if j == height - 1 else (VIOLET, ":") if j < 2 else (BLUE, "x") if j < 5 else (CYAN, "0")
            if n == peak and j == height - 1:
                fill, ch = RED, "X"
            bar += f'<text x="{x:.1f}" y="{base - j * 11}" fill="{fill}">{ch}</text>'
        if bar:
            out.append(f'<g class="b" style="animation-delay:-{rnd.uniform(0, 3):.1f}s">{bar}</g>')
        out.append(f'<text x="{x:.1f}" y="{base + 13}" fill="{FAINT}">.</text>')
        if day.month != month and i < 26 and (month or day.day <= 7):
            out.append(f'<text x="{x:.1f}" y="{base + 32}" fill="{DIM}" font-size="12" font-weight="400">{t["months"][day.month - 1]}</text>')
        month = day.month
    span = f"{t['months'][weeks[0][0].month - 1]} {weeks[0][0].year} - {t['months'][weeks[-1][0].month - 1]} {weeks[-1][0].year}"
    body = (text(PAD, 32, t["weeks"](total), ICE, 16, True) + text(W - PAD, 32, span, DIM, 12, end=True)
            + f'<g text-anchor="middle" font-size="13" font-weight="700">{"".join(out)}</g>' + text(PAD, 246, note, DIM, 12))
    return tile(260, body, f"{span}: {t['weeks'](total)}", ".b{animation:p 3s ease-in-out infinite}@keyframes p{50%{opacity:.7}}")


def main():
    today = dt.date.today()
    with ThreadPoolExecutor(4) as pool:
        current = pool.submit(contributions)
        years = pool.map(contributions, [f"?from={y}-01-01&to={y}-12-31" for y in range(SINCE, today.year + 1)])
        mods = dict(zip(MODULES, pool.map(module, MODULES)))
        total = sum(n for n, _ in years)
        year, days = current.result()

    weeks = {}
    for day, n in days.items():
        start = day - dt.timedelta((day.weekday() + 1) % 7)
        weeks[start] = weeks.get(start, 0) + n
    weeks = sorted(weeks.items())
    peak = max(1, max(n for _, n in weeks))

    files = {"telegram": link("telegram", "@kiri4tanker"), "email": link("email", "kiri4tankerofficial@gmail.com")}
    for lang, t in L.items():
        rnd = random.Random(4)
        files[f"{lang}/info"] = info(t, year, total, mods, today)
        files[f"{lang}/timeline"] = timeline(t, today)
        files |= {f"{lang}/job-{j[0]}": job(t, j) for j in t["jobs"]}
        files |= {f"{lang}/{n.replace('.', '-')}": package(t, n, m) for n, m in mods.items()}
        # звёздочка: основное, выводится ярким
        left = stack(t, [
            ("backend", ["*PHP", "*Laravel", "Symfony", "Python", "SQL"]),
            ("cms", ["*" + t["bitrix"], "*D7", "BitrixVM", "WordPress"]),
            ("api", ["*REST API", "*OpenAPI", "*Swagger", "Postman"]),
            (t["data"], ["*MySQL", "*Redis", "PostgreSQL", "RabbitMQ", "Elasticsearch", "Sphinx"]),
            (t["design"], ["Figma", "Photoshop", "Illustrator", "Miro"]),
        ], t["main"])
        right = stack(t, [
            ("devops", ["*Docker", "*GitHub Actions", "GitLab CI", "CI/CD", "Nginx", "Apache", "Linux"]),
            ("frontend", ["*TypeScript", "*React", "Vue", "JavaScript", "HTML", "CSS", "SCSS", "Tailwind CSS", "Vite", "Webpack"]),
            (t["tools"], ["*PHPUnit", "*PHPStan", "*Claude Code", "Codex", "Composer", "Git", "JetBrains"]),
        ])
        height = max(left[0], right[0]) - 12
        files[f"{lang}/stack-1"], files[f"{lang}/stack-2"] = (tile(height, b, label) for _, b, label in (left, right))
        half = len(weeks) - 26
        files[f"{lang}/activity-1"] = spectrum(t, weeks[:half], peak, t["scale"], rnd)
        files[f"{lang}/activity-2"] = spectrum(t, weeks[half:], peak, f"{t['best']}: {peak}", rnd)

    for name, svg in files.items():
        path = ROOT / "assets" / f"{name}.svg"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(svg, encoding="utf-8", newline="\n")
    print(f"{len(files)} файлов; за год {year}, всего {total}; " + ", ".join(f"{n} {m['version']} {m['installs']}" for n, m in mods.items()))


if __name__ == "__main__":
    main()
