import os
import requests
from flask import Flask, Response, request, stream_with_context

app = Flask(__name__)

JELLYFIN_URL = os.environ.get("JELLYFIN_URL", "http://localhost:8096")
API_KEY      = os.environ.get("JELLYFIN_API_KEY", "558ea5c249a14643b575f8949a08ee9d")
USER_ID      = os.environ.get("JELLYFIN_USER_ID", "ba686ec3f357447489e61bc9521b43d7")

QUALITY_PRESETS = {
    "320p":  (320,  800000),
    "480p":  (480,  1500000),
    "720p":  (720,  4000000),
    "1080p": (1080, 8000000),
    "orig":  (None, 10000000),
}

def jf(path, **params):
    params["api_key"] = API_KEY
    r = requests.get(f"{JELLYFIN_URL}{path}", params=params, timeout=15)
    r.raise_for_status()
    return r.json()

def proxy_url(url):
    r = requests.get(url, stream=True, timeout=60)
    content_type = r.headers.get("Content-Type", "application/octet-stream")
    if "mpegurl" in content_type or url.endswith(".m3u8"):
        base = url.rsplit("/", 1)[0]
        text = r.content.decode("utf-8", errors="replace")
        lines = []
        for line in text.splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                full = stripped if stripped.startswith("http") else f"{base}/{stripped}"
                line = f"/proxy?url={requests.utils.quote(full, safe='')}"
            lines.append(line)
        return Response("\n".join(lines),
                        content_type="application/vnd.apple.mpegurl",
                        headers={"Cache-Control": "no-cache", "Access-Control-Allow-Origin": "*"})
    def gen():
        for chunk in r.iter_content(65536):
            yield chunk
    return Response(stream_with_context(gen()), content_type=content_type,
                    headers={"Access-Control-Allow-Origin": "*"})

@app.route("/proxy")
def proxy():
    url = request.args.get("url", "")
    if not url.startswith("http"):
        url = JELLYFIN_URL + url
    return proxy_url(url)

@app.route("/img/<item_id>")
def img(item_id):
    url = f"{JELLYFIN_URL}/Items/{item_id}/Images/Primary?api_key={API_KEY}&maxWidth=120"
    r = requests.get(url, timeout=10)
    return Response(r.content, content_type=r.headers.get("Content-Type", "image/jpeg"))

@app.route("/keepalive/<item_id>")
def keepalive(item_id):
    # Just a no-op ping so the HLS proxy stays warm - do NOT touch Jellyfin sessions
    return Response("ok", content_type="text/plain")

STYLE = """<style>
*{box-sizing:border-box}
body{font-family:Helvetica,sans-serif;font-size:14px;margin:0;background:#1a1a1a;color:#eee}
.topbar{background:#111;padding:10px 12px;border-bottom:1px solid #333}
.topbar h1{margin:0 0 8px;font-size:20px;color:#fff}
.search-row{display:flex;gap:6px}
.search-row input[type=text]{flex:1;padding:6px 8px;border-radius:6px;border:1px solid #555;background:#222;color:#fff;font-size:14px}
.search-row input[type=submit]{padding:6px 12px;background:#0066cc;color:#fff;border:none;border-radius:6px;font-size:14px}
.section{padding:10px 12px 4px;font-size:12px;color:#888;text-transform:uppercase;letter-spacing:1px}
.card-list{padding:0 8px 8px}
.card{display:flex;align-items:center;background:#252525;border-radius:8px;margin-bottom:8px;overflow:hidden;text-decoration:none;color:#eee}
.card img{width:60px;min-width:60px;height:60px;object-fit:cover}
.card-body{padding:8px 10px;flex:1;min-width:0}
.card-title{font-size:14px;font-weight:bold;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.card-sub{font-size:12px;color:#888;margin-top:2px}
.card-resume{font-size:11px;color:#4af;margin-top:3px}
table{border-collapse:collapse;width:100%;background:#252525}
td,th{padding:12px 10px;border-bottom:1px solid #333;text-align:left;vertical-align:middle}
th{background:#1e1e1e;font-size:12px;color:#888;text-transform:uppercase}
a{color:#4af;text-decoration:none}
.back{display:block;padding:10px 12px;color:#4af;font-size:14px;background:#111;border-bottom:1px solid #333}
.nav{padding:8px 12px;font-size:13px;color:#888}
.nav a{color:#4af;margin:0 6px}
.badge{display:inline-block;font-size:11px;background:#333;color:#aaa;padding:1px 5px;border-radius:3px;margin-left:6px}
.ep-thumb{width:80px;min-width:80px;height:50px;object-fit:cover;border-radius:4px;margin-right:10px}
.ep-plot{font-size:12px;color:#888;margin-top:3px;line-height:1.4}
.bar{padding:8px 12px;font-size:13px;line-height:2}
.bar span{color:#888;margin-right:4px}
.bar a{margin-right:14px;color:#4af}
.bar a.on{font-weight:bold;color:#fff;text-decoration:underline}
</style>"""

def page_shell(body):
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>ShowUp TV</title>"
            f"<meta name='viewport' content='width=device-width,initial-scale=1'>{STYLE}</head>"
            f"<body>{body}</body></html>")

def page_nav(page, pages, base_url, extra=""):
    prev = f'<a href="{base_url}?page={page-1}{extra}">&laquo; Prev</a>' if page > 0 else ""
    nxt  = f'<a href="{base_url}?page={page+1}{extra}">Next &raquo;</a>' if page < pages - 1 else ""
    return f'<div class="nav">{prev} Page {page+1} of {pages} {nxt}</div>'

def ticks_to_hms(ticks):
    s = int(ticks / 10_000_000)
    h, m = divmod(s, 3600)
    m, s = divmod(m, 60)
    return f"{h}h {m}m" if h else f"{m}m {s}s"

def render_cards(items, resume=False):
    html = ""
    for item in items:
        iid   = item["Id"]
        name  = item.get("Name", iid)
        kind  = item.get("Type", "")
        year  = item.get("ProductionYear", "")
        sname = item.get("SeriesName", "")
        href  = f"/show/{iid}" if kind == "Series" else f"/play/{iid}"
        thumb = (f'<img src="/img/{iid}" style="width:60px;min-width:60px;height:60px;object-fit:cover">'
                 if item.get("ImageTags", {}).get("Primary") else
                 '<div style="width:60px;min-width:60px;height:60px;background:#333"></div>')
        sub   = sname if sname else (str(year) if year else kind)
        badge = f'<span class="badge">{kind}</span>' if not sname else ""
        resume_line = ""
        if resume:
            ud    = item.get("UserData", {})
            ticks = ud.get("PlaybackPositionTicks", 0)
            pct   = ud.get("PlayedPercentage", 0)
            if ticks:
                resume_line = f'<div class="card-resume">Resume from {ticks_to_hms(ticks)} ({int(pct)}%)</div>'
        html += (f'<a class="card" href="{href}">{thumb}'
                 f'<div class="card-body"><div class="card-title">{name}{badge}</div>'
                 f'<div class="card-sub">{sub}</div>{resume_line}</div></a>\n')
    return html

@app.route("/")
def index():
    query = request.args.get("q", "").strip()
    page  = int(request.args.get("page", 0))
    limit = 24

    if query:
        data  = jf(f"/Users/{USER_ID}/Items", SearchTerm=query,
                   IncludeItemTypes="Movie,Series", Recursive="true",
                   Limit=limit, StartIndex=page * limit,
                   Fields="Id,Name,Type,ProductionYear,ImageTags,UserData")
        items = data["Items"]
        total = data["TotalRecordCount"]
        pages = max(1, (total + limit - 1) // limit)
        nav   = page_nav(page, pages, "/", f"&q={requests.utils.quote(query)}")
        return page_shell(
            f'<div class="topbar">{search_bar(query)}</div>'
            f'<div class="section">Results for "{query}" ({total})</div>'
            f'<div class="card-list">{render_cards(items)}</div>{nav}')

    resume_html = ""
    try:
        rd = jf(f"/Users/{USER_ID}/Items/Resume", MediaTypes="Video", Limit=6,
                Fields="Id,Name,Type,SeriesName,ImageTags,UserData")
        if rd["Items"]:
            resume_html = (f'<div class="section">Continue Watching</div>'
                           f'<div class="card-list">{render_cards(rd["Items"], resume=True)}</div>')
    except Exception:
        pass

    recent_html = ""
    try:
        ri = jf(f"/Users/{USER_ID}/Items/Latest", IncludeItemTypes="Movie,Episode",
                Limit=8, Fields="Id,Name,Type,SeriesName,ImageTags,UserData,SeriesId,SeasonId")
        if ri:
            recent_html = (f'<div class="section">Recently Added</div>'
                           f'<div class="card-list">{render_cards(ri)}</div>')
    except Exception:
        pass

    data  = jf(f"/Users/{USER_ID}/Items", IncludeItemTypes="Movie,Series",
               Recursive="true", Limit=limit, StartIndex=page * limit,
               SortBy="SortName", SortOrder="Ascending",
               Fields="Id,Name,Type,ProductionYear,ImageTags,UserData")
    items = data["Items"]
    total = data["TotalRecordCount"]
    pages = max(1, (total + limit - 1) // limit)
    nav   = page_nav(page, pages, "/")
    return page_shell(
        f'<div class="topbar">{search_bar("")}</div>'
        f'{resume_html}{recent_html}'
        f'<div class="section">All ({total})</div>'
        f'<div class="card-list">{render_cards(items)}</div>{nav}')

def search_bar(q):
    return (f'<h1>ShowUp TV</h1>'
            f'<form method="get" action="/" class="search-row">'
            f'<input type="text" name="q" value="{q}" placeholder="Search movies &amp; shows...">'
            f'<input type="submit" value="Search"></form>')

@app.route("/show/<series_id>")
def show(series_id):
    info    = jf(f"/Users/{USER_ID}/Items/{series_id}", Fields="Name,ImageTags,Overview")
    name    = info.get("Name", series_id)
    plot    = info.get("Overview", "")
    seasons = jf(f"/Shows/{series_id}/Seasons", UserId=USER_ID,
                 Fields="Id,Name,IndexNumber,ImageTags")
    rows = ""
    for s in seasons["Items"]:
        sid   = s["Id"]
        sname = s.get("Name", "Season")
        thumb = (f'<img src="/img/{sid}" style="width:60px;min-width:60px;height:60px;object-fit:cover">'
                 if s.get("ImageTags", {}).get("Primary") else
                 '<div style="width:60px;min-width:60px;height:60px;background:#333"></div>')
        rows += (f'<a class="card" href="/season/{series_id}/{sid}">{thumb}'
                 f'<div class="card-body"><div class="card-title">{sname}</div></div></a>\n')
    plot_html = (f'<div style="padding:10px 12px;font-size:13px;color:#aaa;line-height:1.5">{plot}</div>'
                 if plot else "")
    return page_shell(
        f'<a class="back" href="/">&#8592; All Shows</a>'
        f'<div style="padding:10px 12px"><div style="font-size:20px;font-weight:bold;color:#fff">{name}</div></div>'
        f'{plot_html}<div class="section">Seasons</div><div class="card-list">{rows}</div>')

@app.route("/season/<series_id>/<season_id>")
def season(series_id, season_id):
    info      = jf(f"/Users/{USER_ID}/Items/{series_id}", Fields="Name")
    show_name = info.get("Name", series_id)
    eps       = jf(f"/Shows/{series_id}/Episodes", UserId=USER_ID, SeasonId=season_id,
                   Fields="Id,Name,IndexNumber,ImageTags,Overview,UserData")
    season_name = ""
    rows = ""
    for ep in eps["Items"]:
        if not season_name:
            season_name = ep.get("SeasonName", "Season")
        eid   = ep["Id"]
        num   = ep.get("IndexNumber", "")
        ename = ep.get("Name", eid)
        plot  = ep.get("Overview", "")
        ud    = ep.get("UserData", {})
        ticks = ud.get("PlaybackPositionTicks", 0)
        pct   = ud.get("PlayedPercentage", 0)
        thumb = (f'<img class="ep-thumb" src="/img/{eid}">'
                 if ep.get("ImageTags", {}).get("Primary") else
                 '<div class="ep-thumb" style="background:#333;border-radius:4px"></div>')
        resume_line = (f'<div class="card-resume">Resume {ticks_to_hms(ticks)} ({int(pct)}%)</div>'
                       if ticks else "")
        plot_line   = (f'<div class="ep-plot">{plot[:120]}{"..." if len(plot) > 120 else ""}</div>'
                       if plot else "")
        rows += (f'<a class="card" href="/play/{eid}" style="align-items:flex-start;padding:8px">'
                 f'{thumb}<div class="card-body"><div class="card-title">Ep {num}: {ename}</div>'
                 f'{resume_line}{plot_line}</div></a>\n')
    return page_shell(
        f'<a class="back" href="/show/{series_id}">&#8592; {show_name}</a>'
        f'<div style="padding:10px 12px"><div style="font-size:18px;font-weight:bold;color:#fff">{season_name}</div></div>'
        f'<div class="card-list">{rows}</div>')

@app.route("/play/<item_id>")
def play(item_id):
    try:
        info = jf(f"/Users/{USER_ID}/Items/{item_id}",
                  Fields="Name,Type,SeriesId,SeasonId,MediaSources,UserData")
        name = info.get("Name", item_id)
        back = "/"
        if info.get("Type") == "Episode":
            back = f"/season/{info.get('SeriesId','')}/{info.get('SeasonId','')}"
    except Exception:
        name = item_id
        back = "/"
        info = {}

    audio_streams = []
    sub_streams   = []
    try:
        for s in info.get("MediaSources", [{}])[0].get("MediaStreams", []):
            if s["Type"] == "Audio":
                audio_streams.append((str(s["Index"]), s.get("DisplayTitle", f"Track {s['Index']}")))
            elif s["Type"] == "Subtitle":
                sub_streams.append((str(s["Index"]), s.get("DisplayTitle", f"Sub {s['Index']}")))
    except Exception:
        pass

    audio_idx = request.args.get("audio", audio_streams[0][0] if audio_streams else None)
    sub_idx   = request.args.get("sub", "off")
    quality   = request.args.get("q", "480p")
    max_width, video_bitrate = QUALITY_PRESETS.get(quality, (480, 1500000))

    start_ticks = None
    try:
        ud = info.get("UserData", {})
        t  = ud.get("PlaybackPositionTicks", 0)
        if t and ud.get("PlayedPercentage", 0) < 95:
            start_ticks = t
    except Exception:
        pass

    raw = (f"{JELLYFIN_URL}/Videos/{item_id}/master.m3u8"
           f"?api_key={API_KEY}"
           f"&MediaSourceId={item_id}"
           f"&VideoCodec=h264"
           f"&AudioCodec=aac"
           f"&VideoBitrate={video_bitrate}"
           f"&AudioBitrate=128000"
           f"&TranscodingProtocol=hls")
    if max_width:
        raw += f"&MaxWidth={max_width}"
    if audio_idx is not None:
        raw += f"&AudioStreamIndex={audio_idx}"
    if sub_idx != "off":
        raw += f"&SubtitleStreamIndex={sub_idx}&SubtitleMethod=Encode"
    if start_ticks:
        raw += f"&StartTimeTicks={start_ticks}"

    proxied = f"/proxy?url={requests.utils.quote(raw, safe='')}"

    def make_bar(label, tracks, param, current, bg, extras):
        if not tracks:
            return ""
        html = f'<div class="bar" style="background:{bg}"><span>{label}:</span>'
        for idx, title in tracks:
            cls = "on" if str(idx) == str(current) else ""
            qs  = "&".join(f"{k}={v}" for k, v in {**extras, param: idx}.items())
            html += f'<a href="/play/{item_id}?{qs}" class="{cls}">{title}</a>'
        return html + "</div>"

    base = {"audio": audio_idx or "", "sub": sub_idx, "q": quality}
    quality_bar = make_bar("Quality",
                           [("320p","320p"),("480p","480p"),("720p","720p"),("1080p","1080p"),("orig","Original")],
                           "q", quality, "#181818", {"audio": audio_idx or "", "sub": sub_idx})
    audio_bar   = make_bar("Audio", audio_streams, "audio", audio_idx, "#111",
                           {"sub": sub_idx, "q": quality}) if len(audio_streams) > 1 else ""
    sub_bar     = make_bar("Subtitles", [("off","Off")] + sub_streams, "sub", sub_idx, "#0d0d0d",
                           {"audio": audio_idx or "", "q": quality}) if sub_streams else ""

    resume_banner = ""
    if start_ticks:
        resume_banner = (f'<div style="padding:6px 12px;background:#004080;font-size:12px;color:#adf">'
                         f'Resuming from {ticks_to_hms(start_ticks)}</div>')

    js = f"""<script>
var ka=setInterval(function(){{var i=new Image();i.src='/keepalive/{item_id}?t='+Date.now();}},30000);
var v=document.getElementById('v');
v.addEventListener('error',function(){{document.getElementById('err').style.display='block';}},false);
</script>"""

    err = (f'<div id="err" style="display:none;padding:16px 12px;color:#f88;font-size:14px">'
           f'Video failed to load. <a href="/play/{item_id}" style="color:#4af">Retry</a>'
           f' &nbsp; <a href="{back}" style="color:#4af">Go Back</a></div>')

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{name}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
body{{margin:0;background:#000;color:#fff;font-family:Helvetica,sans-serif}}
video{{width:100%;display:block;background:#000}}
.back{{display:block;padding:10px 12px;color:#4af;font-size:14px;background:#111;border-bottom:1px solid #333}}
h2{{font-size:15px;margin:8px 12px;color:#fff}}
.bar{{padding:8px 12px;font-size:13px;line-height:2.2}}
.bar span{{color:#888;margin-right:4px}}
.bar a{{margin-right:14px;color:#4af}}
.bar a.on{{font-weight:bold;color:#fff;text-decoration:underline}}
</style></head>
<body>
<a class="back" href="{back}">&#8592; Back</a>
<h2>{name}</h2>
{resume_banner}
<video id="v" controls autoplay src="{proxied}"></video>
{err}
{quality_bar}
{audio_bar}
{sub_bar}
{js}
</body></html>"""

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=6969, threaded=True)
