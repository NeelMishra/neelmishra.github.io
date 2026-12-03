#!/usr/bin/env python3
"""DEF CON Notes: build the channel catalog pages and keep the series registered.

The DEF CON channel snapshot lives in
  blog/cybersecurity/defcon-notes/assets/catalog-data.js
(one row per video plus the list of written talk notes). This tool renders from it:
  blog/cybersecurity/defcon-notes/index.html           hub: topics, search, notes list
  blog/cybersecurity/defcon-notes/topics/<slug>.html   one page per topic (AI first)
and rewrites two marker blocks so the blog explorer and index know about every page:
  blog.js        /* DEFCON-NOTES-TREE:START */ ... /* DEFCON-NOTES-TREE:END */
  blog-posts.js  /* DEFCON-NOTES:START */ ... /* DEFCON-NOTES:END */
It also rewrites the <!--DCN-NAV-->...<!--/DCN-NAV--> block of every talk note so
previous/next links stay in publishing order.

Usage:
  python3 tools/defcon_catalog.py build-data VIDEOS_JSON LABEL_TSV... [--snapshot YYYY-MM-DD]
  python3 tools/defcon_catalog.py add-note VIDEO_ID FILE TITLE SHORT DESC META
  python3 tools/defcon_catalog.py render
"""
from __future__ import annotations

import html
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BASE = REPO / 'blog' / 'cybersecurity' / 'defcon-notes'
DATA = BASE / 'assets' / 'catalog-data.js'
BLOG_JS = REPO / 'blog.js'
POSTS_JS = REPO / 'blog-posts.js'
CHANNEL = 'https://www.youtube.com/@DEFCONConference'

TOPICS = [
  ('ai', 'ai-machine-learning', 'AI &amp; Machine Learning',
   'Attacks on AI systems and AI used for attack and defense: prompt injection, agents and MCP servers, model and runtime bugs, deepfakes, AI red teaming, DARPA&rsquo;s AI Cyber Challenge, and the policy fights around all of it.'),
  ('appsec', 'web-api-appsec', 'Web, API &amp; Application Security',
   'HTTP desync and cache attacks, browser bugs, API authorization flaws, injection classes, WAF bypasses, secure code review, and the craft of bug bounty hunting.'),
  ('cloud', 'cloud-identity-supply-chain', 'Cloud, Identity &amp; Supply Chain',
   'AWS, Azure and GCP misconfigurations, Kubernetes, Active Directory and Kerberos, SSO and OAuth abuse, CI/CD runners, and malicious packages in the software supply chain.'),
  ('exploit', 'exploitation-reversing-malware', 'Exploitation, Reverse Engineering &amp; Malware',
   'Memory corruption, kernel and driver exploits, fuzzing, reverse engineering, malware internals, CTF craft, and the stories behind 0-day chains.'),
  ('redteam', 'red-team-offensive-ops', 'Red Team &amp; Offensive Operations',
   'How offensive teams operate: methodology, command and control, EDR evasion, post-exploitation, lateral movement, adversary emulation, and password cracking.'),
  ('blueteam', 'blue-team-dfir-threat-intel', 'Blue Team, DFIR &amp; Threat Intelligence',
   'Detection engineering, logging, forensics, incident response, threat hunting, honeypots and deception, and tracking ransomware crews and state actors.'),
  ('network', 'networks-protocols', 'Networks &amp; Protocols',
   'TCP/IP, DNS, BGP, VPNs and firewalls, internet-wide scanning, packet analysis, and attacks on the plumbing everything else rides on.'),
  ('wireless', 'wireless-rf-telecom', 'Wireless, RF &amp; Telecom',
   'Wi-Fi, Bluetooth, LoRa, software-defined radio, cellular networks and signalling, phone phreaking, VoIP, and ham radio.'),
  ('hardware', 'hardware-iot-embedded', 'Hardware, IoT &amp; Embedded',
   'Firmware extraction, JTAG and UART, glitching and side channels, CPU and GPU bugs, routers, cameras and other consumer IoT, game consoles, and DEF CON&rsquo;s electronic badges.'),
  ('mobile', 'mobile-operating-systems', 'Mobile &amp; Operating Systems',
   'Android and iOS security, Windows, macOS and Linux internals, boot chains, sandboxes, trusted execution environments, and hypervisors.'),
  ('vehicles', 'cars-aviation-space-maritime', 'Cars, Aviation, Space &amp; Maritime',
   'Cars, keyless entry and EV charging, trucks and trains, aircraft and avionics, drones, satellites, and ships.'),
  ('ics', 'ics-ot-critical-infrastructure', 'ICS, OT &amp; Critical Infrastructure',
   'PLCs and SCADA, industrial protocols, power grids, water systems, building automation, data-center facilities, and smart cities.'),
  ('crypto', 'cryptography-privacy', 'Cryptography, Privacy &amp; Anonymity',
   'Broken ciphers and protocols, TLS and PKI, post-quantum migration, passwords and passkeys, Tor, surveillance, tracking, and censorship.'),
  ('blockchain', 'cryptocurrency-payments-fraud', 'Cryptocurrency, Payments &amp; Fraud',
   'Cryptocurrency and smart-contract hacks, wallets, payment cards, ATMs, point-of-sale terminals, and banking fraud.'),
  ('osint', 'osint-social-engineering', 'OSINT, Social Engineering &amp; Influence',
   'Open-source intelligence and reconnaissance, social engineering and vishing, scams, missing-persons hunts, and influence operations.'),
  ('physical', 'physical-security-lockpicking', 'Physical Security &amp; Lockpicking',
   'Locks and lockpicking, safes, doors, RFID badge cloning, physical penetration tests, and tamper-evident seals.'),
  ('bio', 'biohacking-medical-devices', 'Biohacking &amp; Medical Devices',
   'Medical devices, hospital networks, health data, insulin pumps and pacemakers, and DIY biology.'),
  ('policy', 'policy-law-elections', 'Policy, Law, Elections &amp; Society',
   'Election and voting-machine security, regulation, government and military voices, vulnerability disclosure, ethics, and civil liberties.'),
  ('community', 'careers-community-culture', 'Careers, Community &amp; Culture',
   'Careers and getting started, DEF CON Groups, contests and ceremonies, documentaries, interviews, and hacker history.'),
]
TOPIC_BY_KEY = {t[0]: t for t in TOPICS}

KNOWN_TRACKS = {
  'main': 'Main stage', 'mainstage': 'Main stage', 'ai': 'AI Village', 'ai village': 'AI Village', 'appsec': 'AppSec Village',
  'owasp': 'OWASP', 'bugbounty': 'Bug Bounty Village', 'iot': 'IoT Village', 'ics': 'ICS Village', 'carhack': 'Car Hacking Village',
  'aerospace': 'Aerospace Village', 'maritime': 'Maritime Hacking Village', 'biohack': 'Biohacking Village',
  'physsec': 'Physical Security Village', 'rf': 'RF Village', 'recon': 'Recon Village', 'osint4good': 'OSINT for Good',
  'policy': 'Policy', 'cpv': 'Crypto &amp; Privacy Village', 'ccv': 'Cryptocurrency Village', 'payment': 'Payment Village',
  'adversary': 'Adversary Village', 'phv': 'Packet Hacking Village', 'mobile': 'Mobile Hacking', 'dcgroups': 'DEF CON Groups',
  'hackerstown': 'HackersTown', 'event': 'Event', 'video team': 'Video Team', 'videoteam': 'Video Team', 'wisp': 'WISP',
  'meacs': 'MEACS', 'quantum': 'Quantum Village', 'gamehack': 'Game Hacking Village', 'bethematch': 'Be The Match',
  'cryptoprivacy': 'Crypto &amp; Privacy Village', 'nixvegas': 'NixVegas', 'csit village': 'CSIT Village',
  'csit vilage': 'CSIT Village',
}


# ---------------------------------------------------------------- data helpers

def esc(s: str) -> str:
  return html.escape(s, quote=True)


def edition_of(title: str) -> str:
  t = title
  m = re.search(r'D+E?F+E?\s*CO?P?N\s*-?\s*(\d{1,2})(?!\d)', t, re.I) or re.match(r'\s*DC\s?(\d{2})\b', t)
  if m and 3 <= int(m.group(1)) <= 40:
    n = int(m.group(1))
    return 'DEF CON 28 (Safe Mode)' if n == 28 else 'DEF CON %d' % n
  if re.search(r'Safe Mode', t, re.I) or re.search(r'DEF CON 2020', t, re.I):
    return 'DEF CON 28 (Safe Mode)'
  if re.search(r'D[CS][SC]G\s*1|DEF CON SG|DEF CON Singapore', t, re.I):
    return 'DEF CON Singapore 1'
  if re.search(r'DEF ?CON China', t, re.I):
    return 'DEF CON China'
  return 'Other uploads'


def edition_rank(ed: str) -> float:
  """Higher = newer. Used for newest-first ordering."""
  m = re.match(r'DEF CON (\d+)', ed)
  if m:
    return float(m.group(1))
  return {'DEF CON Singapore 1': 33.5, 'DEF CON China': 26.5}.get(ed, -1.0)


def edition_year(ed: str) -> str:
  m = re.match(r'DEF CON (\d+)', ed)
  if m:
    return str(1992 + int(m.group(1)))
  return {'DEF CON Singapore 1': '2026', 'DEF CON China': '2018&ndash;2019'}.get(ed, '')


def split_title(title: str):
  """Return (display_title, track_label or '')."""
  t = re.sub(r'\s+', ' ', title).strip()
  track = ''
  # suffix form: "Speaker - Talk - DEF CON 27 AI Village"
  m = re.search(r'\s*-\s*DEF ?CON \d+\s*(.*)$', t)
  if m and not re.match(r'\s*D+E?F', t):
    rest = m.group(1).strip()
    if re.search(r'village', rest, re.I):
      track = rest
    t = t[:m.start()].strip()
  # prefix: "DEF CON 34 - Track - ..." / "DEF CON 33 Recon Village - ..." / "DEF CON Safe Mode X Village - ..."
  t = re.sub(r'^\s*D+E?F+E?\s*CO?P?N\s*-?\s*(\d+)\s*', '', t, flags=re.I) if re.match(r'\s*D+E?F+E?\s*CO?P?N\s*-?\s*\d', t, re.I) else t
  t = re.sub(r'^(DCSG1|DSCG1|DCSG 1|DEF CON SG ?1?|DEF CON Singapore 1?|DEF CON Safe Mode|DEF CON China( Party)?( \d{4})?( \d\.\d| Beta)?|DC30 DCGVR( Talks)?)\s*', '', t, flags=re.I)
  t = re.sub(r'^DEF ?CON\s*-\s*', '', t.lstrip(' -'), flags=re.I)
  m = re.match(r'([A-Za-z0-9&\' ]{2,40}?\b(?:Village|Vilage))\s*-\s*(.+)$', t, re.I)
  if m:
    track, t = m.group(1).strip(), m.group(2)
  else:
    m = re.match(r'([A-Za-z0-9& ]{2,14})\s*-\s*(.+)$', t)
    if m and m.group(1).strip().lower() in KNOWN_TRACKS:
      track, t = KNOWN_TRACKS[m.group(1).strip().lower()], m.group(2)
  if track.lower() in KNOWN_TRACKS:
    track = KNOWN_TRACKS[track.lower()]
  t = re.sub(r'\s{2,}', ' ', t).strip(' -')
  if track == 'Main stage':
    track = ''
  return t or title, track


ACRONYMS = {'Ai': 'AI', 'Ics': 'ICS', 'Iot': 'IoT', 'Caad': 'CAAD', 'Bcos': 'BCOS', 'Csit': 'CSIT', 'Se': 'SE', 'Bic': 'BiC',
            'Dc': 'DC', 'Xr': 'XR', 'Hhv': 'HHV', 'Ot': 'OT', 'Rf': 'RF', 'Appsec': 'AppSec', 'Dcg': 'DCG', 'Ics/Scada': 'ICS/SCADA',
            'Owasp': 'OWASP', 'Meacs': 'MEACS', 'Ica': 'ICA', 'Dcgvr': 'DCGVR', 'Osint': 'OSINT', 'R00tz': 'R00tz', 'Wisp': 'WISP'}


def norm_track(t: str) -> str:
  t = (t or '').strip()
  if not t:
    return ''
  out = []
  for w in t.split():
    c = w.capitalize()
    if c in ACRONYMS:
      w = ACRONYMS[c]
    elif w.isupper() or w.islower():
      w = c
    out.append(w)
  t = ' '.join(out)
  t = re.sub(r'\bBio ?Hacking\b', 'Biohacking', t, flags=re.I)
  t = re.sub(r'\bCrypto (?:and|&) Privacy\b', 'Crypto & Privacy', t, flags=re.I)
  t = re.sub(r'\bBlock Chain\b', 'Blockchain', t)
  t = re.sub(r'^SE Village$', 'Social Engineering Village', t)
  t = re.sub(r'\bVil+age\b', 'Village', t, flags=re.I)
  t = re.sub(r'\bDef Con\b', 'DEF CON', t)
  t = re.sub(r'^Safe Mode ', '', t)
  t = re.sub(r' (Of|For) ', lambda m: ' ' + m.group(1).lower() + ' ', t)
  return t


def load_data() -> dict:
  src = DATA.read_text(encoding='utf-8')
  body = src[src.index('{'):src.rindex('}') + 1]
  return json.loads(body)


def save_data(d: dict) -> None:
  DATA.parent.mkdir(parents=True, exist_ok=True)
  rows = ',\n'.join(json.dumps(v, ensure_ascii=False, separators=(',', ':')) for v in d['videos'])
  d['topics'] = [[k, slug, html.unescape(label)] for k, slug, label, _ in TOPICS]
  head = {k: v for k, v in d.items() if k not in ('videos', 'notes')}
  out = ('/* DEF CON channel catalog for the DEF CON Notes series. Generated by tools/defcon_catalog.py. */\n'
         'window.DEFCON_CATALOG = {\n'
         + ''.join('%s:%s,\n' % (json.dumps(k), json.dumps(v, ensure_ascii=False)) for k, v in head.items())
         + '"fields":["id","title","edition","track","seconds","views","topic"],\n'
         + '"notes":' + json.dumps(d.get('notes', []), ensure_ascii=False, indent=1) + ',\n'
         + '"videos":[\n' + rows + '\n]};\n')
  DATA.write_text(out, encoding='utf-8')


# ---------------------------------------------------------------- page chrome

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">\n'
         '  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
         '  <link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;700;800&family=Playfair+Display:wght@400;500;600;700&family=Syne:wght@600;700;800&display=swap" rel="stylesheet">')


def page(root: str, rel_url: str, title: str, desc: str, body: str, extra_head: str = '', extra_scripts: str = '') -> str:
  return f'''<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="description" content="{esc(desc)}">
  <link rel="canonical" href="https://neelmishra.github.io/blog/{rel_url}">
  <title>{title} | Neel Mishra</title>
  {FONTS}
  <link rel="stylesheet" href="{root}styles.css">
  <link rel="stylesheet" href="{root}blog.css">
  <link rel="stylesheet" href="{root}blog/cybersecurity/defcon-notes/assets/defcon-notes.css">{extra_head}
</head>
<body>
  <header class="site-header">
    <a class="brand" href="{root}index.html">Neel Mishra</a>
    <nav class="nav-links" aria-label="Primary">
      <a href="{root}index.html">Home</a>
      <a href="{root}experience.html">Experience</a>
      <a href="{root}projects.html">Projects</a>
      <a href="{root}blog.html" class="active">Blog</a>
      <a href="{root}index.html#contact">Contact</a>
    </nav>
  </header>

  <div class="blog-post-layout" data-mobile-sidebar>
    <aside class="blog-sidebar">
      <nav class="blog-nav" aria-label="Blog explorer"></nav>
      <div class="toc-section"><h4>Table of Contents</h4><ul></ul></div>
    </aside>

    <article class="blog-post-content">
{body}
    </article>
  </div>

  <footer class="site-footer">
    <p>Copyright 2026 Neel Mishra</p>
    <p>Built for GitHub Pages</p>
  </footer>

  <script src="{root}script.js"></script>
  <script src="{root}blog-posts.js"></script>
  <script src="{root}blog.js"></script>{extra_scripts}
  <script data-goatcounter="https://neelmishra.goatcounter.com/count"
          async src="//gc.zgo.at/count.js"></script>
</body>
</html>
'''


def fmt_dur(sec) -> str:
  if not sec:
    return ''
  m = int(round(sec / 60))
  return '%d min' % m if m < 60 else '%d h %02d min' % (m // 60, m % 60)


def fmt_views(v) -> str:
  if not v:
    return ''
  if v >= 1_000_000:
    return '%.1fM views' % (v / 1e6)
  if v >= 1000:
    return '%dK views' % round(v / 1000) if v >= 10000 else '%.1fK views' % (v / 1000)
  return '%d views' % v


def video_li(v, notes_by_vid, note_prefix: str) -> str:
  vid, title, ed, track, sec, views, topic = v
  disp, _ = split_title(title)
  bits = []
  if track:
    bits.append('<span class="dc-track">%s</span>' % esc(track))
  if sec:
    bits.append(fmt_dur(sec))
  meta = ' &middot; '.join(bits)
  note = ''
  if vid in notes_by_vid:
    note = ' <a class="dc-note-link" href="%s%s">Read my notes</a>' % (note_prefix, esc(notes_by_vid[vid]['file'].split('/', 1)[1]))
  return ('<li><a href="https://www.youtube.com/watch?v=%s" rel="noopener">%s</a>%s%s</li>'
          % (vid, esc(disp), (' <span class="dc-meta">%s</span>' % meta) if meta else '', note))


def notes_by_video(d) -> dict:
  return {n['video']: n for n in d.get('notes', [])}


# ---------------------------------------------------------------- topic pages

def edition_chart(counts: dict, label: str) -> str:
  """Small inline column chart of talks per edition (chronological)."""
  eds = sorted((e for e in counts if e != 'Other uploads'), key=edition_rank)
  if not eds:
    return ''
  W, H, top, bottom, left, right = 960, 230, 26, 58, 44, 12
  n = len(eds)
  slot = (W - left - right) / n
  bw = max(6.0, slot * 0.62)
  mx = max(counts[e] for e in eds)
  step = 10 if mx <= 60 else 20 if mx <= 120 else 50
  ymax = ((mx + step - 1) // step) * step
  ph = H - top - bottom
  parts = []
  for g in range(0, ymax + 1, step):
    y = top + ph - ph * g / ymax
    parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{W-right}" y2="{y:.1f}" stroke="#e7dfcd" stroke-width="1"/>'
                 f'<text x="{left-8}" y="{y+4:.1f}" text-anchor="end" font-size="12" fill="#4a5a53">{g}</text>')
  peak = max(eds, key=lambda e: counts[e])
  for i, e in enumerate(eds):
    c = counts[e]
    x = left + i * slot + (slot - bw) / 2
    h = ph * c / ymax
    y = top + ph - h
    fill = '#0a8f6a' if e == peak else '#7cc4ad'
    short = e.replace(' (Safe Mode)', '').replace('DEF CON Singapore 1', 'SG1').replace('DEF CON China', 'CN').replace('DEF CON ', 'DC')
    parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{max(h,0.5):.1f}" rx="2" fill="{fill}"><title>{esc(e)}: {c}</title></rect>')
    if e == peak or (c >= mx * 0.55 and n <= 40):
      parts.append(f'<text x="{x+bw/2:.1f}" y="{y-6:.1f}" text-anchor="middle" font-size="12" font-weight="700" fill="#13201a">{c}</text>')
    if n <= 18 or i % 2 == (n - 1) % 2 or e == peak:
      parts.append(f'<text x="{x+bw/2:.1f}" y="{H-bottom+18}" text-anchor="middle" font-size="11.5" fill="#4a5a53">{short}</text>')
  parts.append(f'<text x="{left}" y="{H-12}" font-size="12" fill="#4a5a53">Talks per conference edition on the channel, oldest to newest (DC28 = 2020 Safe Mode, SG1 = DEF CON Singapore, CN = DEF CON China).</text>')
  aria = f'Column chart of {label} talks per DEF CON edition. The most is {counts[peak]} at {peak}.'
  return (f'<figure class="dc-chart"><svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(aria)}" '
          f'xmlns="http://www.w3.org/2000/svg" font-family="Manrope, Arial, sans-serif">{"".join(parts)}</svg></figure>')


def render_topic(d, idx: int, by_topic, notes) -> str:
  key, slug, label, blurb = TOPICS[idx]
  vids = by_topic[key]
  root = '../../../../'
  groups = defaultdict(list)
  for v in vids:
    groups[v[2]].append(v)
  eds = sorted(groups, key=edition_rank, reverse=True)
  counts = {e: len(groups[e]) for e in groups}
  top = sorted((v for v in vids if v[5]), key=lambda v: -v[5])[:6]
  nb = notes
  topic_notes = [n for n in d.get('notes', []) if any(v[0] == n['video'] for v in vids)]

  prev_t = TOPICS[idx - 1] if idx > 0 else None
  next_t = TOPICS[idx + 1] if idx + 1 < len(TOPICS) else None
  L = []
  L.append('      <a class="back-to-blog" href="%sblog.html#cybersecurity">&#8592; Cybersecurity</a>' % root)
  L.append('      <div class="post-series-nav">\n        <a href="../index.html">Cybersecurity &middot; DEF CON Notes &middot; Talks by Topic</a>\n        <span>&middot; Topic %d of %d</span>\n      </div>\n' % (idx + 1, len(TOPICS)))
  L.append('      <h1>DEF CON Talks: %s</h1>' % label)
  L.append('      <p class="post-meta">December 2026 &middot; Catalog of %d talks</p>\n' % len(vids))
  L.append('      <p class="dc-lede">%s</p>\n' % blurb)
  L.append('      <div class="callout"><strong>Credits.</strong> Every talk here was given by the speakers named in its title and published by DEF CON on its official YouTube channel, <a href="%s">DEF CON Conference</a>. Titles are shown as DEF CON published them, minus the edition prefix, and each one links to the video on YouTube. Each talk sits under one topic, chosen from its title and track. The <a href="../index.html#method">method notes</a> explain how. Channel snapshot: %s.</div>\n' % (CHANNEL, d['snapshot_human']))
  L.append('      <div class="dc-filter"><label for="dc-filter-input">Filter this topic</label><input id="dc-filter-input" type="search" placeholder="Type a word from a title or speaker, e.g. %s" autocomplete="off"><p class="dc-filter-count" aria-live="polite"></p></div>\n' % ('agent' if key == 'ai' else 'firmware' if key == 'hardware' else 'attack'))
  L.append('      <h2 id="at-a-glance">At a glance</h2>')
  peak = max(counts, key=lambda e: counts[e])
  newest = eds[0]
  L.append('      <p>%d talks on the channel fall under this topic. The busiest edition is %s with %d. The newest are from %s, listed first below.</p>' % (len(vids), peak, counts[peak], newest))
  L.append('      ' + edition_chart(counts, label))
  if top:
    L.append('      <h3 id="most-watched">Most watched</h3>\n      <ol class="dc-top">')
    for v in top:
      disp, _ = split_title(v[1])
      L.append('        <li><a href="https://www.youtube.com/watch?v=%s" rel="noopener">%s</a> <span class="dc-meta">%s &middot; %s</span></li>' % (v[0], esc(disp), v[2], fmt_views(v[5])))
    L.append('      </ol>\n      <p class="dc-small">View counts are rounded figures from the snapshot date and will have grown since.</p>\n')
  if topic_notes:
    L.append('      <h3 id="written-notes">Talks with written notes</h3>\n      <ul class="dc-notes-list">')
    for n in topic_notes:
      L.append('        <li><a href="../%s">%s</a></li>' % (esc(n['file']), n['title']))
    L.append('      </ul>\n')
  L.append('      <div class="dc-groups">')
  for e in eds:
    gid = 'ed-' + re.sub(r'[^a-z0-9]+', '-', e.lower()).strip('-')
    yr = edition_year(e)
    L.append('      <section class="dc-group">\n        <h2 id="%s">%s%s <span class="dc-count">%d</span></h2>\n        <ul class="dc-list">' % (gid, e, (' (%s)' % yr) if yr and 'Safe Mode' not in e else (' (2020)' if 'Safe Mode' in e else ''), len(groups[e])))
    for v in groups[e]:
      L.append('          ' + video_li(v, nb, '../ai/'))
    L.append('        </ul>\n      </section>')
  L.append('      </div>\n')
  L.append('      <nav class="post-nav" aria-label="Series navigation">')
  L.append('        <a href="%s">&#8592; %s</a>' % (('%s.html' % prev_t[1]) if prev_t else '../index.html', prev_t[2] if prev_t else 'All topics'))
  L.append('        <a href="%s">%s &#8594;</a>' % (('%s.html' % next_t[1]) if next_t else '../index.html', next_t[2] if next_t else 'All topics'))
  L.append('      </nav>')
  body = '\n'.join(L)
  desc = 'Every DEF CON talk on %s published on the official DEF CON YouTube channel, %d videos grouped by conference edition with links.' % (html.unescape(label), len(vids))
  rel = 'cybersecurity/defcon-notes/topics/%s.html' % slug
  return page(root, rel, 'DEF CON Talks: %s' % label, desc, body,
              extra_scripts='\n  <script src="../assets/defcon-catalog.js"></script>')


# ---------------------------------------------------------------- hub

def render_hub(d, by_topic, notes) -> str:
  root = '../../../'
  total = len(d['videos'])
  ed_counts = Counter(v[2] for v in d['videos'])
  L = []
  L.append('      <a class="back-to-blog" href="%sblog.html#cybersecurity">&#8592; Cybersecurity</a>' % root)
  L.append('      <div class="post-series-nav">\n        <a href="%sblog.html#folder-cybersecurity--defcon-notes">Cybersecurity &middot; DEF CON Notes</a>\n        <span>&middot; Series overview</span>\n      </div>\n' % root)
  L.append('      <h1>DEF CON Talks by Topic: A Map of the Official Channel</h1>')
  L.append('      <p class="post-meta">December 2026 &middot; Catalog of %s talks</p>\n' % format(total, ','))
  L.append('      <p class="dc-lede">DEF CON has published %s videos on its <a href="%s">official YouTube channel</a>, from a lone recording of DEF CON 3 in 1995 to the DEF CON 34 talks of August 2026. The channel lists them newest first, so finding every talk on one subject means scrolling through years of uploads. This series sorts the whole channel into %d topics, with <a href="topics/ai-machine-learning.html">AI &amp; Machine Learning</a> first. Each topic page groups its talks by conference edition and links every one to its video.</p>\n' % (format(total, ','), CHANNEL, len(TOPICS)))
  L.append('      <div class="callout"><strong>Credits.</strong> The talks belong to their speakers, and the recordings to DEF CON, which publishes them free on <a href="%s">youtube.com/@DEFCONConference</a>. This catalog only organizes links to them. The <a href="#notes">talk notes</a> in this series are my own write-ups. Each one names the speakers, links the video at the timestamps it discusses, and points to the speakers&rsquo; papers and code.</div>\n' % CHANNEL)

  ai_key = TOPICS[0]
  ai_n = len(by_topic['ai'])
  L.append('      <h2 id="ai">Start here: AI &amp; Machine Learning</h2>')
  ai_recent = sum(1 for v in by_topic['ai'] if v[2] in ('DEF CON 34', 'DEF CON Singapore 1'))
  L.append('      <a class="dc-feature" href="topics/%s.html"><span class="dc-feature-k">Topic 1 &middot; %d talks</span><strong>%s</strong><span>%s</span><span class="dc-feature-stat">%d of them are from 2026: DEF CON 34 and DEF CON Singapore.</span></a>\n' % (ai_key[1], ai_n, ai_key[2], ai_key[3], ai_recent))

  L.append('      <h2 id="notes">AI talk notes</h2>')
  if notes:
    L.append('      <p>Detailed notes on recent DEF CON AI talks, newest talks first. Each note credits the speakers, links the moments in the video it discusses, and adds diagrams, background and defender takeaways.</p>\n      <ol class="dc-notes-list">')
    for n in d['notes']:
      L.append('        <li><a href="%s">%s</a> <span class="dc-meta">%s</span></li>' % (esc(n['file']), n['title'], n.get('speakers', '')))
    L.append('      </ol>\n')
  else:
    L.append('      <p>Detailed notes on recent DEF CON AI talks are being added one at a time, newest talks first. Each one will appear here and in the AI topic page as it is published.</p>\n')

  L.append('      <h2 id="topics">All %d topics</h2>' % len(TOPICS))
  L.append('      <div class="dc-topic-grid">')
  for i, (key, slug, label, blurb) in enumerate(TOPICS):
    L.append('        <a class="dc-topic-card%s" href="topics/%s.html"><span class="dc-topic-n">%d talks</span><strong>%s</strong><span>%s</span></a>' % (' is-ai' if key == 'ai' else '', slug, len(by_topic[key]), label, blurb))
  L.append('      </div>\n')

  L.append('      <h2 id="search">Search every talk</h2>')
  L.append('      <div class="dc-filter dc-search"><label for="dc-search-input">Search all %s titles and speakers</label><input id="dc-search-input" type="search" placeholder="e.g. prompt injection, Kaminsky, satellite, DEF CON 34" autocomplete="off"><p class="dc-filter-count" aria-live="polite">Loads the catalog when you start typing.</p><ol class="dc-results"></ol></div>\n' % format(total, ','))

  L.append('      <h2 id="editions">Editions on the channel</h2>')
  L.append('      <p>DEF CON numbers its Las Vegas conferences from DEF CON 1 in 1993, so DEF CON <em>N</em> took place in 1992 + <em>N</em>. The channel holds recordings from DEF CON 3 onward, plus the online-only Safe Mode edition of 2020 and the DEF CON China and DEF CON Singapore events. Many early editions have only a few uploads, and from DEF CON 23 on the channel also carries village talks.</p>')
  L.append('      <div class="table-wrap"><table class="dc-ed-table"><thead><tr><th>Edition</th><th>Year</th><th>Videos</th><th>AI talks</th></tr></thead><tbody>')
  ai_by_ed = Counter(v[2] for v in by_topic['ai'])
  for e in sorted(ed_counts, key=edition_rank, reverse=True):
    L.append('        <tr><td>%s</td><td>%s</td><td>%d</td><td>%s</td></tr>' % (e, '2020' if 'Safe Mode' in e else edition_year(e), ed_counts[e], ai_by_ed.get(e, 0) or '&ndash;'))
  L.append('      </tbody></table></div>\n')

  L.append('      <h2 id="method">How the talks were sorted</h2>')
  L.append('      <ul>')
  L.append('        <li><strong>Source.</strong> The full video list of the DEF CON Conference channel as of %s: %s uploads, including talks, panels, village sessions, contests, ceremonies and documentaries.</li>' % (d['snapshot_human'], format(total, ',')))
  L.append('        <li><strong>One topic per talk.</strong> Each video was given one primary topic from its title, using the village or track named in it (Car Hacking Village, Recon Village and so on) as a strong hint. A talk about breaking an AI agent through a browser goes under AI, not web security, because the AI system is what the talk is about. When AI is central to a talk, AI wins the tie.</li>')
  L.append('        <li><strong>Edition.</strong> Read from the title. Uploads whose titles name no edition, such as DEF CON Groups updates and film-contest entries, are listed under &ldquo;Other uploads&rdquo;.</li>')
  L.append('        <li><strong>Limits.</strong> Titles are short and some are jokes, so a few talks will sit under a neighboring topic. Use the search box when a topic page doesn&rsquo;t have what you expect. Videos DEF CON adds or removes after the snapshot are not reflected.</li>')
  L.append('      </ul>\n')
  L.append('      <nav class="post-nav" aria-label="Series navigation">')
  L.append('        <a href="%sblog.html#cybersecurity">&#8592; All Cybersecurity</a>' % root)
  L.append('        <a href="topics/%s.html">%s &#8594;</a>' % (TOPICS[0][1], TOPICS[0][2]))
  L.append('      </nav>')
  desc = 'All %s talks on the official DEF CON YouTube channel sorted into %d topics, AI first, with links to every video, a search box, and detailed notes on recent DEF CON AI talks.' % (format(total, ','), len(TOPICS))
  return page(root, 'cybersecurity/defcon-notes/index.html', 'DEF CON Talks by Topic: A Map of the Official Channel', desc, '\n'.join(L),
              extra_scripts='\n  <script src="assets/defcon-catalog.js"></script>')


# ---------------------------------------------------------------- registries

def js_str(s: str) -> str:
  return "'" + s.replace('\\', '\\\\').replace("'", "\\'") + "'"


def tree_block(d, by_topic) -> str:
  ind = '      '
  topics = ',\n'.join("%s      { title: %s, file: 'cybersecurity/defcon-notes/topics/%s.html', links: [] }"
                      % (ind, js_str(html.unescape(t[2]) + ' (%d talks)' % len(by_topic[t[0]])), t[1]) for t in TOPICS)
  notes = d.get('notes', [])
  out = [ind + "{\n" + ind + "  name: 'defcon-notes',\n" + ind + "  label: 'DEF CON Notes',\n" + ind + "  children: [",
         ind + "    { title: 'Overview: DEF CON Talks by Topic', file: 'cybersecurity/defcon-notes/index.html', links: [] },"]
  if notes:
    nl = ',\n'.join("%s      { title: %s, file: %s, links: [] }" % (ind, js_str(html.unescape(n['short'])), js_str('cybersecurity/defcon-notes/' + n['file'])) for n in notes)
    out.append(ind + "    {\n" + ind + "      name: 'ai-talk-notes',\n" + ind + "      label: 'AI Talk Notes',\n" + ind + "      children: [\n" + nl + "\n" + ind + "      ]\n" + ind + "    },")
  out.append(ind + "    {\n" + ind + "      name: 'talks-by-topic',\n" + ind + "      label: 'Talks by Topic',\n" + ind + "      children: [\n" + topics + "\n" + ind + "      ]\n" + ind + "    }")
  out.append(ind + "  ]\n" + ind + "}")
  return '\n'.join(out)


def posts_block(d, by_topic) -> str:
  L = []
  total = len(d['videos'])
  L.append("  'cybersecurity/defcon-notes/index.html': { category: 'cybersecurity', series: 'Cybersecurity &middot; DEF CON Notes', title: 'DEF CON Talks by Topic: A Map of the Official Channel', description: %s, meta: 'December 2026 &middot; Catalog of %s talks' },"
           % (js_str('All %s talks on the official DEF CON YouTube channel sorted into %d topics with AI first, plus a search box and detailed notes on recent DEF CON AI talks.' % (format(total, ','), len(TOPICS))), format(total, ',')))
  for n in d.get('notes', []):
    L.append("  %s: { category: 'cybersecurity', series: 'Cybersecurity &middot; DEF CON Notes &middot; AI Talk Notes', title: %s, description: %s, meta: %s },"
             % (js_str('cybersecurity/defcon-notes/' + n['file']), js_str(n['title']), js_str(n['desc']), js_str(n['meta'])))
  for key, slug, label, blurb in TOPICS:
    L.append("  'cybersecurity/defcon-notes/topics/%s.html': { category: 'cybersecurity', series: 'Cybersecurity &middot; DEF CON Notes &middot; Talks by Topic', title: %s, description: %s, meta: 'December 2026 &middot; %d talks' },"
             % (slug, js_str('DEF CON Talks: ' + label), js_str(blurb), len(by_topic[key])))
  return '\n'.join(L)


def splice(path: Path, start: str, end: str, block: str) -> None:
  src = path.read_text(encoding='utf-8')
  a = src.index(start) + len(start)
  b = src.index(end)
  indent = '      ' if path == BLOG_JS else '  '
  path.write_text(src[:a] + '\n' + block + '\n' + indent + src[b:], encoding='utf-8')


def fix_note_navs(d) -> None:
  notes = d.get('notes', [])
  for i, n in enumerate(notes):
    p = BASE / n['file']
    if not p.exists():
      continue
    src = p.read_text(encoding='utf-8')
    if '<!--DCN-NAV-->' not in src:
      continue
    prev = ('../%s' % notes[i - 1]['file'], '&#8592; ' + notes[i - 1]['short']) if i > 0 else ('../index.html#notes', '&#8592; All DEF CON notes')
    nxt = ('../%s' % notes[i + 1]['file'], notes[i + 1]['short'] + ' &#8594;') if i + 1 < len(notes) else ('../topics/ai-machine-learning.html', 'All DEF CON AI talks &#8594;')
    nav = ('<!--DCN-NAV-->\n      <nav class="post-nav" aria-label="Series navigation">\n        <a href="%s">%s</a>\n        <a href="%s">%s</a>\n      </nav>\n      <!--/DCN-NAV-->'
           % (prev[0], prev[1], nxt[0], nxt[1]))
    src = re.sub(r'<!--DCN-NAV-->.*?<!--/DCN-NAV-->', lambda m: nav, src, flags=re.S)
    src = re.sub(r'(<span class="dcn-index">)Note \d+ of \d+(</span>)', lambda m: '%sNote %d of %d%s' % (m.group(1), i + 1, max(len(notes), 50), m.group(2)), src)
    p.write_text(src, encoding='utf-8')


def render() -> None:
  d = load_data()
  by_topic = defaultdict(list)
  for v in d['videos']:
    by_topic[v[6]].append(v)
  notes = notes_by_video(d)
  (BASE / 'topics').mkdir(parents=True, exist_ok=True)
  (BASE / 'index.html').write_text(render_hub(d, by_topic, notes), encoding='utf-8')
  for i, t in enumerate(TOPICS):
    (BASE / 'topics' / ('%s.html' % t[1])).write_text(render_topic(d, i, by_topic, notes), encoding='utf-8')
  splice(BLOG_JS, '/* DEFCON-NOTES-TREE:START */', '/* DEFCON-NOTES-TREE:END */', tree_block(d, by_topic))
  splice(POSTS_JS, '/* DEFCON-NOTES:START */', '/* DEFCON-NOTES:END */', posts_block(d, by_topic))
  fix_note_navs(d)
  print('rendered hub + %d topic pages; %d notes; %d videos' % (len(TOPICS), len(d.get('notes', [])), len(d['videos'])))


# ---------------------------------------------------------------- commands

def build_data(videos_json: str, label_files, snapshot: str) -> None:
  entries = json.load(open(videos_json, encoding='utf-8'))['entries']
  labels = {}
  for f in label_files:
    for line in open(f, encoding='utf-8'):
      line = line.rstrip('\n')
      if not line:
        continue
      vid, key = line.split('\t')
      if key not in TOPIC_BY_KEY:
        raise SystemExit('bad key %r for %s' % (key, vid))
      labels[vid] = key
  missing = [e['id'] for e in entries if e['id'] not in labels]
  if missing:
    raise SystemExit('%d videos have no label, e.g. %s' % (len(missing), missing[:5]))
  old = {}
  if DATA.exists():
    old = load_data()
  vids = []
  for e in entries:
    title = re.sub(r'\s+', ' ', e.get('title') or '').strip()
    _, track = split_title(title)
    vids.append([e['id'], title, edition_of(title), norm_track(html.unescape(track)), e.get('duration') or 0, e.get('view_count') or 0, labels[e['id']]])
  y, m, dd = snapshot.split('-')
  months = 'January February March April May June July August September October November December'.split()
  d = {'snapshot': snapshot, 'snapshot_human': '%d %s %s' % (int(dd), months[int(m) - 1], y), 'channel': CHANNEL,
       'count': len(vids), 'notes': old.get('notes', []), 'videos': vids}
  save_data(d)
  print('wrote', DATA, len(vids), 'videos', Counter(v[6] for v in vids).most_common())


def add_note(video, file, title, short, desc, meta, speakers='') -> None:
  d = load_data()
  d.setdefault('notes', [])
  d['notes'] = [n for n in d['notes'] if n['video'] != video]
  d['notes'].append({'video': video, 'file': file, 'title': title, 'short': short, 'desc': desc, 'meta': meta, 'speakers': speakers})
  save_data(d)
  render()


if __name__ == '__main__':
  a = sys.argv[1:]
  if not a:
    raise SystemExit(__doc__)
  if a[0] == 'build-data':
    snap = '2026-12-03'
    if '--snapshot' in a:
      i = a.index('--snapshot'); snap = a[i + 1]; del a[i:i + 2]
    build_data(a[1], a[2:], snap)
  elif a[0] == 'add-note':
    add_note(*a[1:])
  elif a[0] == 'render':
    render()
  else:
    raise SystemExit(__doc__)
