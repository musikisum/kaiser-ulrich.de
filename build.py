#!/usr/bin/env python3
"""Statischer Site-Generator für kaiser-ulrich.de – nur Python-Standardbibliothek.

    python build.py           einmal bauen (Ausgabe nach out/)
    python build.py --watch   bauen und bei jeder Änderung automatisch neu bauen

Quellen
    src/pages/        Seiten als HTML-Fragmente; der Pfad bestimmt die URL:
                        src/pages/chorleitung/index.html  ->  /chorleitung/
                        src/pages/chorleitung/choere.html ->  /chorleitung/choere/
    src/templates/    Seitenrahmen (base.html für Unterseiten, home.html für die Startseite)
    src/assets/       CSS und JavaScript, landen unter /assets/
    data/             JSON-Daten, navigation.json (Menü) und redirects.json (alte URLs)
    public/           Bilder, PDFs, Medien … werden 1:1 nach out/ übernommen

Kopf einer Seite (HTML-Kommentar ganz am Anfang der Datei):
    <!--
    title: Chöre
    description: Kurzbeschreibung für Suchmaschinen
    -->

Platzhalter im Seiteninhalt: {{ name }} oder {{ name argument }}, z. B. {{ articles }}.
Die verfügbaren Namen stehen unten im Abschnitt „Bausteine“.
"""

import hashlib
import html
import json
import os
import re
import shutil
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'src'
PAGES = SRC / 'pages'
TEMPLATES = SRC / 'templates'
ASSETS = SRC / 'assets'
DATA = ROOT / 'data'
PUBLIC = ROOT / 'public'
OUT = ROOT / 'out'

SITE_URL = 'https://kaiser-ulrich.de'
SITE_NAME = 'Ulrich Kaiser'

# Dateien aus public/, die nicht übernommen werden (werden vom Script erzeugt oder sind auf GitHub Pages wirkungslos)
PUBLIC_SKIP = set()


class BuildError(Exception):
    pass


# ---------------------------------------------------------------------------
# Hilfsfunktionen
# ---------------------------------------------------------------------------

def esc(value):
    return html.escape(str(value or ''), quote=True)


MD_LINK = re.compile(r'\[([^\]]+)\]\(((?:[^()\s]|\([^()\s]*\))+)\)')


def is_external(href):
    return href.startswith(('http://', 'https://')) or href.lower().endswith('.pdf')


def link(href, label, cls=None):
    attrs = f' href="{esc(href)}"'
    if cls:
        attrs += f' class="{cls}"'
    if is_external(href):
        attrs += ' target="_blank" rel="noopener"'
    return f'<a{attrs}>{label}</a>'


def md(text):
    """Text escapen und Markdown-Links [Text](URL) in HTML-Links umwandeln."""
    if not text:
        return ''
    return MD_LINK.sub(lambda m: link(html.unescape(m.group(2)), m.group(1)), esc(text))


def load_json(name):
    path = DATA / name
    try:
        return json.loads(path.read_text('utf-8'))
    except json.JSONDecodeError as e:
        raise BuildError(f'{path.relative_to(ROOT)}: ungültiges JSON ({e})')


_asset_hashes = {}


def asset_url(rel):
    """URL einer Datei aus src/assets mit Versionsparameter (damit Browser nach Änderungen neu laden)."""
    path = ASSETS / rel
    if not path.exists():
        raise BuildError(f'Asset nicht gefunden: src/assets/{rel}')
    digest = hashlib.md5(path.read_bytes()).hexdigest()[:8]
    return f'/assets/{rel}?v={digest}'


# ---------------------------------------------------------------------------
# Seiten einlesen
# ---------------------------------------------------------------------------

META_RE = re.compile(r'\A\s*<!--(.*?)-->', re.S)
HEAD_RE = re.compile(r'<!--\s*head\s*-->(.*?)<!--\s*/head\s*-->', re.S)


class Page:
    def __init__(self, path):
        self.path = path
        rel = path.relative_to(PAGES).as_posix()
        self.rel = rel
        text = path.read_text('utf-8')
        self.meta = {}
        m = META_RE.match(text)
        if m:
            for line in m.group(1).splitlines():
                if ':' in line:
                    key, value = line.split(':', 1)
                    self.meta[key.strip()] = value.strip()
            text = text[m.end():]
        self.head = ''
        h = HEAD_RE.search(text)
        if h:
            self.head = h.group(1).strip()
            text = text[:h.start()] + text[h.end():]
        self.body = text.strip()

        if rel == '404.html':
            self.url, self.out = '/404.html', '404.html'
        elif rel == 'index.html':
            self.url, self.out = '/', 'index.html'
        elif rel.endswith('/index.html'):
            base = rel[:-len('index.html')]
            self.url, self.out = '/' + base, base + 'index.html'
        else:
            base = rel[:-len('.html')] + '/'
            self.url, self.out = '/' + base, base + 'index.html'

        self.title = self.meta.get('title', '')
        if not self.title:
            raise BuildError(f'src/pages/{rel}: Kopfzeile „title:“ fehlt')

    @property
    def in_sitemap(self):
        return self.url != '/404.html' and self.meta.get('sitemap', 'ja') != 'nein'


def load_pages():
    return {p.url: p for p in (Page(f) for f in sorted(PAGES.rglob('*.html')))}


# ---------------------------------------------------------------------------
# Navigation
# ---------------------------------------------------------------------------

class Navigation:
    def __init__(self, pages):
        self.sections = load_json('navigation.json')
        self.pages = pages
        self.labels = {}
        for s in self.sections:
            s.setdefault('url', s['path'])
            self.labels[s['path']] = s['title']
            for p in s.get('pages', []):
                self.labels.setdefault(p['url'], p['title'])

    def section_for(self, url):
        for s in self.sections:
            if url.startswith(s['path']):
                return s
        return None

    def main_nav(self, url):
        current = self.section_for(url)
        items = []
        for s in self.sections:
            cur = ' aria-current="true"' if s is current else ''
            items.append(f'<li><a href="{esc(s["url"])}"{cur}>{esc(s["title"])}</a></li>')
        return '<ul>' + ''.join(items) + '</ul>'

    def sub_nav(self, url):
        s = self.section_for(url)
        if not s:
            # Seiten außerhalb des Menüs (Impressum, Sitemap …): leere Spalte, damit das Layout gleich bleibt
            return '<div class="subnav subnav--empty" aria-hidden="true"></div>'
        if not s.get('pages'):
            head_cur = ' aria-current="page"' if url == s['url'] else ''
            return (f'<nav class="subnav" aria-label="{esc(s["title"])}">'
                    f'<a class="subnav__title" href="{esc(s["url"])}"{head_cur}>{esc(s["title"])}</a></nav>')
        items = []
        # Der längste passende Eintrag ist der aktive (z. B. /publikationen/artikel/wikimedia/ -> Artikel)
        active = max((p['url'] for p in s['pages'] if url.startswith(p['url'])), key=len, default=None)
        for p in s['pages']:
            if p['url'] == url:
                attr = ' aria-current="page"'
            elif p['url'] == active:
                attr = ' aria-current="true"'
            else:
                attr = ''
            items.append(f'<li><a href="{esc(p["url"])}"{attr}>{esc(p["title"])}</a></li>')
        head_cur = ' aria-current="page"' if url == s['url'] else ''
        return (f'<nav class="subnav" aria-label="{esc(s["title"])}">'
                f'<a class="subnav__title" href="{esc(s["url"])}"{head_cur}>{esc(s["title"])}</a>'
                f'<ul>{"".join(items)}</ul></nav>')

    def breadcrumb(self, page):
        url = page.url
        crumbs = [('/', 'Home')]
        parts = [p for p in url.strip('/').split('/') if p]
        for i in range(1, len(parts) + 1):
            prefix = '/' + '/'.join(parts[:i]) + '/'
            if prefix == url:
                break
            label = self.labels.get(prefix) or (self.pages[prefix].title if prefix in self.pages else None)
            if not label:
                continue
            href = prefix if prefix in self.pages else None
            s = self.section_for(prefix)
            if href is None and s and s['path'] == prefix:
                href = s['url']
            crumbs.append((href, label))
        items = []
        for href, label in crumbs:
            items.append(f'<li><a href="{esc(href)}">{esc(label)}</a></li>' if href else f'<li>{esc(label)}</li>')
        current = self.labels.get(url) or page.title
        items.append(f'<li aria-current="page">{esc(current)}</li>')
        return '<nav class="breadcrumb" aria-label="Brotkrumen"><ol>' + ''.join(items) + '</ol></nav>'


# ---------------------------------------------------------------------------
# Bausteine für Platzhalter in Seiten: {{ name }} / {{ name argument }}
# Jede Funktion bekommt (argument, page, site) und gibt HTML zurück.
# ---------------------------------------------------------------------------

def c_articles(arg, page, site):
    """Liste aller Artikel aus data/articles.json"""
    items = []
    for a in load_json('articles.json'):
        href = a.get('link')
        title = esc(a['title'])
        if href:
            title_html = link(href, f'»{title}«')
        else:
            title_html = f'»{md(a["title"])}«'
        parts = [title_html, ', in: <i>' + md(a.get('parent')) + '</i>']
        for key in ('additional', 'issue'):
            if a.get(key):
                parts.append(' ' + md(a[key]))
        if a.get('details'):
            parts.append(', ' + md(a['details']))
        parts.append('.')
        badge = ''
        if href:
            kind = 'PDF' if href.lower().endswith('.pdf') else ('online' if is_external(href) else 'Seite')
            if a.get('access') == 'closed':
                badge = f' <span class="badge badge--closed" title="kein freier Zugang">{kind}</span>'
            else:
                badge = f' <span class="badge badge--open" title="frei zugänglich">{kind}</span>'
        elif a.get('access') == 'closed':
            badge = ' <span class="badge badge--closed">nicht online verfügbar</span>'
        if a.get('local'):
            badge += f' <a class="badge badge--link" href="{esc(a["local"])}">HTML-Fassung</a>'
        items.append(f'<li>{"".join(parts)}{badge}</li>')
    return '<ol class="biblio" reversed>' + '\n'.join(items) + '</ol>'


def c_count(arg, page, site):
    """Anzahl der Einträge einer JSON-Datei, z. B. {{ count articles }}"""
    return str(len(load_json(f'{arg}.json')))


def c_asset(arg, page, site):
    return asset_url(arg)


def c_books(arg, page, site):
    """Publikationen mit Abbildung: {{ books verlage }}, {{ books openbooks }}, {{ books musik }}"""
    items = []
    for b in load_json(f'{arg}.json'):
        img = f'<img src="{esc(b["image"])}" alt="" loading="lazy">'
        if b.get('link'):
            img = link(b['link'], img)
        title = esc(b['title']) + (f'. {esc(b["subtitle"])}' if b.get('subtitle') else '')
        title_html = link(b['link'], f'<i>{title}</i>') if b.get('link') else f'<i>{title}</i>'
        details = f' {md(b["details"])},' if b.get('details') else ','
        items.append(f'<li><div class="books__cover">{img}</div>'
                     f'<p>{title_html}{details} {esc(b.get("location", ""))} {esc(b.get("year", ""))}.</p></li>')
    return '<ul class="books">\n' + '\n'.join(items) + '\n</ul>'


def visible_tutorials():
    """Tutorials aus data/summary.json ohne die mit Kategorie »doNotShow«"""
    return [t for t in load_json('summary.json')['tutorials'] if 'doNotShow' not in (t.get('categories') or [])]


def c_tutorials(arg, page, site):
    """Tutorials aus data/summary.json, neueste zuerst"""
    tutorials = sorted(visible_tutorials(), key=lambda t: t.get('modified', ''), reverse=True)
    items = []
    for t in tutorials:
        date = t.get('modified', '')[:10]
        date_de = '.'.join(reversed(date.split('-'))) if date else ''
        items.append(f'<li>{link(t["link"], "<i>" + esc(t["title"]) + "</i>")}<br>'
                     f'{md(t.get("abstract"))} <span class="small">(Stand: {date_de})</span></li>')
    return '<ul class="entries">\n' + '\n'.join(items) + '\n</ul>'


def c_tutorial_count(arg, page, site):
    return str(len(visible_tutorials()))


def c_timeline(arg, page, site):
    """Liste mit Datum links und Text rechts (vita, vortraege, fortbildungen); umkehrbar per Knopf"""
    rows = []
    for item in load_json(f'{arg}.json'):
        rows.append(f'<li><span class="dated__date">{esc(item["left"])}</span>'
                    f'<span class="dated__text">{md(item["right"])}</span></li>')
    return ('<div class="reversible">'
            '<button type="button" class="button reverse-button" hidden>Reihenfolge umdrehen ⇅</button>'
            '<ol class="dated">\n' + '\n'.join(rows) + '\n</ol></div>')


def c_evaluations(arg, page, site):
    out = []
    for e in load_json('evaluations.json'):
        courses = ''.join(f'<li>{md(c)}</li>' for c in e.get('courses', []))
        note = f'<p>{md(e["annotation"])}</p>' if e.get('annotation') else ''
        out.append(f'<section class="evaluation"><h3>{esc(e["semester"])}</h3>'
                   f'<p class="small">Bewerteter Unterricht:</p><ul>{courses}</ul>{note}'
                   f'<p>{link(e["link"], "Evaluationsergebnisse", "button")}</p></section>')
    return '\n'.join(out)


def youtube_embed(url, title):
    """YouTube erst nach Klick laden (Datenschutz); ohne JavaScript Link zu YouTube."""
    vid = url.rstrip('/').split('/')[-1].split('?')[0]
    return (f'<figure class="video video--youtube" data-youtube="https://www.youtube-nocookie.com/embed/{esc(vid)}" data-title="{esc(title)}">'
            f'<a class="yt-consent" href="https://www.youtube.com/watch?v={esc(vid)}">'
            f'<span class="yt-consent__play" aria-hidden="true"></span>'
            f'<span class="yt-consent__text"><b>Video abspielen</b>'
            f'<small>Beim Abspielen wird das Video von YouTube (Google) geladen; dabei werden Daten wie Ihre IP-Adresse an YouTube übertragen.</small></span>'
            f'</a></figure>')


def c_youtube(arg, page, site):
    """{{ youtube URL | Titel }}"""
    url, _, title = (arg or '').partition('|')
    return youtube_embed(url.strip(), title.strip())


def c_talks_online(arg, page, site):
    """Videos, Vorlesungen und Folien aus data/vortraege-online.json"""
    data = load_json('vortraege-online.json')
    groups = [('Videos', 'Vorträge (Video)'), ('Vorlesungen', 'Vorlesungen'), ('Slides', 'Folien')]
    out = []
    for key, label in groups:
        items = [d for d in data if d.get('group') == key]
        if not items:
            continue
        out.append(f'<h2>{label}</h2>')
        for d in items:
            url = d['url']
            if url.endswith('.mp4'):
                poster = f' poster="{esc(d["poster"])}"' if d.get('poster') else ''
                media = f'<figure class="video"><video controls preload="none" src="{esc(url)}"{poster} style="aspect-ratio: 16/9"></video></figure>'
            elif 'youtube' in url:
                media = youtube_embed(url, d['description'])
            else:
                media = (f'<figure class="video video--slides"><iframe src="{esc(url)}" title="{esc(d["description"])}" loading="lazy"></iframe></figure>'
                         f'<p><a href="{esc(url)}" target="_blank" rel="noopener">Folien im eigenen Fenster öffnen</a></p>')
            info = ''
            if d.get('details'):
                info += f'<p>{md(d["details"])}</p>'
            if d.get('abstract'):
                info += f'<p><b>Abstract:</b> {md(d["abstract"])}</p>'
            out.append(f'<details class="accordion"><summary><b>{esc(d["description"])}</b></summary>'
                       f'<div class="accordion__body">{media}{info}</div></details>')
    return '\n'.join(out)


# --- Lehrveranstaltungen (Semesterauswahl, Wochenkalender, Liste) ---

DAYS = [('Montag', 'Mo'), ('Dienstag', 'Di'), ('Mittwoch', 'Mi'), ('Donnerstag', 'Do'), ('Freitag', 'Fr')]
CAL_START, CAL_END, CAL_HOUR_PX = 10, 19, 56


def to_minutes(value):
    value = (value or '').strip()
    if not value:
        return None
    try:
        if ':' not in value:
            return int(value)
        h, m = value.split(':', 1)
        return int(h) * 60 + int(m or 0)
    except ValueError:
        return None


def fmt_time(minutes):
    return f'{minutes // 60}:{minutes % 60:02d}'


def layout_day(events):
    """Überschneidende Termine nebeneinander anordnen (wie bisher im Wochenkalender)"""
    events = sorted(events, key=lambda e: e['start'])
    result, group, group_end = [], [], -1

    def flush():
        lanes = max(e['lane'] for e in group) + 1
        for e in group:
            result.append({**e, 'lanes': lanes})

    for ev in events:
        if group and ev['start'] >= group_end:
            flush()
            group = []
        used = [e['lane'] for e in group if e['end'] > ev['start']]
        lane = 0
        while lane in used:
            lane += 1
        group.append({**ev, 'lane': lane})
        group_end = max(group_end, ev['end'])
    if group:
        flush()
    return result


def course_link(item):
    """Optionale Seminarseite einer Lehrveranstaltung (Property "Link" in unterricht.json)."""
    href = (item.get('Link') or '').strip()
    if href and not href.startswith(('https://', 'http://', '/')):
        raise BuildError(f'unterricht.json: Link bei »{item.get("Title")}« muss mit https:// beginnen: {href}')
    return href


def week_calendar(semester):
    hours = list(range(CAL_START, CAL_END))
    height = len(hours) * CAL_HOUR_PX
    total = (CAL_END - CAL_START) * 60
    cols = ['<div class="cal__corner"></div>'] + [f'<div class="cal__day">{short}</div>' for _, short in DAYS]
    times = ''.join(f'<span style="top:{i * CAL_HOUR_PX}px">{h}:00</span>' for i, h in enumerate(hours))
    cols.append(f'<div class="cal__times" style="height:{height}px">{times}</div>')
    lines = ''.join(f'<i style="top:{(i + 1) * CAL_HOUR_PX}px"></i>' for i in range(len(hours) - 1))
    for day, _ in DAYS:
        events = []
        for item in semester.get('unterricht') or []:
            if item.get('DayOfWeek') != day:
                continue
            start, dur = to_minutes(item.get('Start')), to_minutes(item.get('Duration'))
            if start is None:
                continue
            end = start + (dur or 0)
            if end > start and end > CAL_START * 60 and start < CAL_END * 60:
                events.append({'item': item, 'start': start, 'end': end})
        boxes = []
        for e in layout_day(events):
            top = max(e['start'] - CAL_START * 60, 0)
            bottom = min(e['end'] - CAL_START * 60, total)
            style = (f'top:{top / 60 * CAL_HOUR_PX:.1f}px;height:{(bottom - top) / 60 * CAL_HOUR_PX:.1f}px;'
                     f'left:calc({e["lane"] / e["lanes"] * 100:.3f}% + 2px);width:calc({100 / e["lanes"]:.3f}% - 4px)')
            t = f'{fmt_time(e["start"])}–{fmt_time(e["end"])}'
            # Zeilen, die unter die Zeitangabe passen; Rest wird mit »…« abgeschnitten
            box_h = (bottom - top) / 60 * CAL_HOUR_PX
            clamp = max(1, int((box_h - 6 - 14) // 15))
            href = course_link(e['item'])
            hint = ' – zur Seminarseite' if href else ''
            arrow = ' <span aria-hidden="true">↗</span>' if href else ''
            attrs = f'style="{style}" title="{esc(e["item"]["Title"])} ({t} Uhr){hint}"'
            inner = (f'<small>{t}{arrow}</small>'
                     f'<b style="-webkit-line-clamp:{clamp};line-clamp:{clamp}">{esc(e["item"]["Title"])}</b>')
            if href:
                target = ' target="_blank" rel="noopener"' if is_external(href) else ''
                boxes.append(f'<a class="cal__event" href="{esc(href)}"{target} {attrs}>{inner}</a>')
            else:
                boxes.append(f'<div class="cal__event" {attrs}>{inner}</div>')
        cols.append(f'<div class="cal__col" style="height:{height}px">{lines}{"".join(boxes)}</div>')
    return '<div class="cal-wrap"><div class="cal">' + ''.join(cols) + '</div></div>'


def course_duration(time, title):
    if title == 'Sprechstunde':
        return ' | Dauer: 60 Minuten'
    if title == 'Open Music Academy':
        return ''
    return {
        '0:45': ' | Dauer: 45 Minuten (1 SWS/Seminar)',
        '60': ' | Dauer: 60 Minuten (1 SWS/Übung)', '1:00': ' | Dauer: 60 Minuten (1 SWS/Übung)',
        '1:30': ' | Dauer: 90 Minuten (2 SWS/Seminar)',
        '2:00': ' | Dauer: 120 Minuten (2 SWS/Übung)', '2:0': ' | Dauer: 120 Minuten (2 SWS/Übung)',
        '2:15': ' | Dauer: 135 Minuten (3 SWS/Seminar)',
    }.get((time or '').strip(), '')


def c_courses(arg, page, site):
    semesters = load_json('unterricht.json')
    options = ''.join(f'<option value="sem-{i}">{esc(s["name"])}</option>' for i, s in enumerate(semesters))
    panels = []
    for i, s in enumerate(semesters):
        parts = [f'<h2>{esc(s["name"])}</h2>']
        if s.get('annotations'):
            parts.append(f'<p>{md(s["annotations"])}</p>')
        parts.append(week_calendar(s))
        last_day = None
        for item in s.get('unterricht') or []:
            day = item.get('DayOfWeek')
            if day not in dict(DAYS):
                continue
            if day != last_day:
                parts.append(f'<h3 class="course-day">{esc(day)}</h3>')
                last_day = day
            href = course_link(item)
            title = link(href, esc(item['Title'])) if href else esc(item['Title'])
            parts.append(f'<div class="course"><p class="course__title">{title}</p>'
                         f'<p class="course__meta">{esc(day)} | Beginn: {esc(item.get("Start"))} Uhr'
                         f'{esc(course_duration(item.get("Duration"), item.get("Title")))}</p>'
                         f'<p>{md(item.get("Description"))}</p></div>')
        hidden = '' if i == 0 else ' hidden'
        panels.append(f'<section class="semester" id="sem-{i}"{hidden}>' + '\n'.join(parts) + '</section>')
    select = (f'<p class="semester-select" hidden><label for="semester-wahl">Semester: </label>'
              f'<select id="semester-wahl">{options}</select></p>')
    return select + '\n'.join(panels)


def c_sitemap(arg, page, site):
    """Übersicht aller Seiten nach Navigation; Seiten außerhalb des Menüs folgen am Ende."""
    listed = {'/', page.url}
    blocks = []
    for s in site.nav.sections:
        listed.update([s['url'], s['path']])
        items = []
        for p in s.get('pages', []):
            listed.add(p['url'])
            items.append(f'<li><a href="{esc(p["url"])}">{esc(p["title"])}</a></li>')
        sub = f'<ul>{"".join(items)}</ul>' if items else ''
        blocks.append(f'<li><a href="{esc(s["url"])}">{esc(s["title"])}</a>{sub}</li>')
    rest = sorted((p for p in site.pages.values() if p.in_sitemap and p.url not in listed),
                  key=lambda p: p.url)
    if rest:
        items = ''.join(f'<li><a href="{esc(p.url)}">{esc(p.title)}</a></li>' for p in rest)
        blocks.append(f'<li>Weitere Seiten<ul>{items}</ul></li>')
    return '<ul class="sitemap">\n<li><a href="/">Startseite</a></li>\n' + '\n'.join(blocks) + '\n</ul>'


COMPONENTS = {
    'youtube': c_youtube,
    'sitemap': c_sitemap,
    'articles': c_articles,
    'count': c_count,
    'asset': c_asset,
    'books': c_books,
    'tutorials': c_tutorials,
    'tutorial-count': c_tutorial_count,
    'timeline': c_timeline,
    'evaluations': c_evaluations,
    'talks-online': c_talks_online,
    'courses': c_courses,
}

PLACEHOLDER = re.compile(r'\{\{\s*([\w-]+)(?:\s+(.*?))?\s*\}\}')


def render(text, ctx, page, site, where):
    def repl(m):
        name, arg = m.group(1), m.group(2)
        if arg is None and name in ctx:
            return ctx[name]
        if name in COMPONENTS:
            return COMPONENTS[name](arg, page, site)
        raise BuildError(f'{where}: unbekannter Platzhalter {{{{ {name} }}}}')
    return PLACEHOLDER.sub(repl, text)


# ---------------------------------------------------------------------------
# Ausgabe
# ---------------------------------------------------------------------------

class Site:
    def __init__(self):
        self.pages = load_pages()
        self.nav = Navigation(self.pages)
        self.written = set()      # relative Pfade aller erzeugten Dateien in out/
        self.changed = 0

    def write(self, rel, content):
        """Datei nur schreiben, wenn sich der Inhalt geändert hat (vermeidet unnötige Reloads im Live Server)."""
        target = OUT / rel
        data = content.encode('utf-8')
        self.written.add(Path(rel).as_posix())
        if target.exists() and target.read_bytes() == data:
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        self.changed += 1

    def render_page(self, page):
        where = f'src/pages/{page.rel}'
        content = render(page.body, {}, page, self, where)
        template_name = page.meta.get('template', 'base') + '.html'
        tpl_path = TEMPLATES / template_name
        if not tpl_path.exists():
            raise BuildError(f'{where}: Template {template_name} nicht gefunden')
        canonical = SITE_URL + page.url if page.url != '/404.html' else ''
        doctitle = page.meta.get('doctitle') or (page.title if page.url == '/' else f'{page.title} | {SITE_NAME}')
        ctx = {
            'title': esc(page.title),
            'doctitle': esc(doctitle),
            'description': esc(page.meta.get('description', '')),
            'canonical': esc(canonical),
            'url': esc(page.url),
            'head': page.head,
            'content': content,
            'mainnav': self.nav.main_nav(page.url),
            'subnav': self.nav.sub_nav(page.url),
            'breadcrumb': self.nav.breadcrumb(page) if page.url not in ('/', '/404.html') else '',
            'year': time.strftime('%Y'),
        }
        out = render(tpl_path.read_text('utf-8'), ctx, page, self, f'src/templates/{template_name}')
        self.write(page.out, out)

    def render_redirects(self):
        for old, new in load_json('redirects.json').items():
            if old in self.pages:
                raise BuildError(f'redirects.json: {old} ist gleichzeitig eine Seite')
            target = SITE_URL + new
            doc = ('<!DOCTYPE html>\n<html lang="de"><head><meta charset="utf-8">'
                   f'<title>Weiterleitung</title><link rel="canonical" href="{esc(target)}">'
                   f'<meta name="robots" content="noindex"><meta http-equiv="refresh" content="0; url={esc(new)}">'
                   f'</head><body><p>Diese Seite ist umgezogen: <a href="{esc(new)}">{esc(target)}</a></p></body></html>\n')
            self.write(old.strip('/') + '/index.html', doc)

    def render_sitemap(self):
        urls = sorted(p.url for p in self.pages.values() if p.in_sitemap)
        lines = ['<?xml version="1.0" encoding="UTF-8"?>',
                 '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        lines += [f'  <url><loc>{SITE_URL}{u}</loc></url>' for u in urls]
        lines.append('</urlset>\n')
        self.write('sitemap.xml', '\n'.join(lines))

    def build(self):
        for page in self.pages.values():
            self.render_page(page)
        self.render_redirects()
        self.render_sitemap()


# ---------------------------------------------------------------------------
# Statische Dateien: public/ und src/assets/ nach out/ übernehmen.
# Auf demselben Laufwerk per Hardlink (schnell, kein zusätzlicher Speicher), sonst als Kopie.
# ---------------------------------------------------------------------------

def sync_tree(src_root, dest_prefix, skip, written):
    linked = 0
    for dirpath, dirnames, filenames in os.walk(src_root):
        dirnames[:] = [d for d in dirnames if not d.startswith('.')]
        for name in filenames:
            src = Path(dirpath) / name
            rel_src = src.relative_to(src_root).as_posix()
            if rel_src in skip:
                continue
            rel = f'{dest_prefix}{rel_src}'
            dest = OUT / rel
            written.add(rel)
            if dest.exists():
                try:
                    if os.path.samefile(src, dest):
                        continue
                except OSError:
                    pass
                st_s, st_d = src.stat(), dest.stat()
                if st_s.st_size == st_d.st_size and int(st_s.st_mtime) == int(st_d.st_mtime):
                    continue
                dest.unlink()
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(src, dest)
            except OSError:
                shutil.copy2(src, dest)
            linked += 1
    return linked


def prune(written):
    """Dateien in out/ löschen, die nicht mehr erzeugt werden (z. B. umbenannte Seiten)."""
    removed = 0
    for dirpath, dirnames, filenames in os.walk(OUT, topdown=False):
        for name in filenames:
            path = Path(dirpath) / name
            if path.relative_to(OUT).as_posix() not in written:
                path.unlink()
                removed += 1
        if Path(dirpath) != OUT and not os.listdir(dirpath):
            os.rmdir(dirpath)
    return removed


def build_all():
    start = time.time()
    OUT.mkdir(exist_ok=True)
    site = Site()
    site.build()
    synced = sync_tree(PUBLIC, '', PUBLIC_SKIP, site.written)
    synced += sync_tree(ASSETS, 'assets/', set(), site.written)
    removed = prune(site.written)
    ms = (time.time() - start) * 1000
    print(f'[{time.strftime("%H:%M:%S")}] {len(site.pages)} Seiten, {site.changed} geändert, '
          f'{synced} Dateien übernommen, {removed} entfernt ({ms:.0f} ms)')


# ---------------------------------------------------------------------------
# Watch-Modus
# ---------------------------------------------------------------------------

def snapshot():
    state = {}
    for base in (SRC, DATA, PUBLIC):
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if not d.startswith('.')]
            for name in filenames:
                p = os.path.join(dirpath, name)
                try:
                    st = os.stat(p)
                    state[p] = (st.st_mtime_ns, st.st_size)
                except OSError:
                    pass
    return state


def safe_build():
    try:
        build_all()
        return True
    except BuildError as e:
        print(f'[{time.strftime("%H:%M:%S")}] FEHLER: {e}')
    except Exception:
        traceback.print_exc()
    return False


def watch():
    script_mtime = os.stat(__file__).st_mtime_ns
    safe_build()
    print('Watch-Modus aktiv – beobachte src/, data/, public/ (Beenden mit Strg+C)')
    before = snapshot()
    while True:
        time.sleep(0.4)
        if os.stat(__file__).st_mtime_ns != script_mtime:
            print('build.py wurde geändert – bitte den Watch-Modus neu starten.')
            script_mtime = os.stat(__file__).st_mtime_ns
        now = snapshot()
        if now != before:
            time.sleep(0.15)          # Editor fertig schreiben lassen
            before = snapshot()
            safe_build()


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    if '--watch' in sys.argv:
        try:
            watch()
        except KeyboardInterrupt:
            print('\nbeendet.')
    else:
        try:
            build_all()
        except BuildError as e:
            print(f'FEHLER: {e}')
            sys.exit(1)
