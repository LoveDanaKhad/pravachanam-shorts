"""Render a vertical Short (1080x1920) from a source video using a design template.

Graphics (background, logo, frame) are drawn with Pillow into a PNG with a
transparent window for the video. All text is drawn by libass (ASS file), so
Telugu / Devanagari shaping works the same on every computer.
"""
import json
import os
import re
import subprocess
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from fontTools.ttLib import TTFont

W, H = 1080, 1920

FONT_FILES = {
    "PS Fraunces": "PSFraunces.ttf",
    "PS Fraunces Italic": "PSFrauncesItalic.ttf",
    "PS Cormorant": "PSCormorant.ttf",
    "PS Cormorant Italic": "PSCormorantItalic.ttf",
    "PS Inter SemiBold": "PSInterSemiBold.ttf",
    "PS Inter Medium": "PSInterMedium.ttf",
    "PS Telugu": "PSTelugu.ttf",
    "PS Devanagari": "PSDevanagari.ttf",
    "PS Manrope Bold": "PSManropeBold.ttf",
}


def load_template(tdir):
    with open(os.path.join(tdir, "template.json"), encoding="utf-8") as f:
        t = json.load(f)
    t["dir"] = tdir
    return t


def _rgb(hexs):
    hexs = hexs.lstrip("#")
    return tuple(int(hexs[i:i + 2], 16) for i in (0, 2, 4))


def _ass_color(hexs, alpha=0):
    r, g, b = _rgb(hexs)
    return "&H%02X%02X%02X%02X" % (alpha, b, g, r)


@lru_cache(None)
def _ass_scale(font_path):
    """libass sizes fonts by ascent+descent; convert a CSS em size to ASS size."""
    f = TTFont(font_path)
    os2 = f["OS/2"]
    upm = f["head"].unitsPerEm
    return (os2.usWinAscent + os2.usWinDescent) / upm


class Fonts:
    def __init__(self, fonts_dir):
        self.dir = fonts_dir

    def path(self, family):
        return os.path.join(self.dir, FONT_FILES[family])

    def pil(self, family, px):
        return ImageFont.truetype(self.path(family), px)

    def ass_size(self, family, css_px):
        return round(css_px * _ass_scale(self.path(family)), 1)

    def width(self, family, px, text, spacing=0.0):
        f = self.pil(family, px)
        return f.getlength(text) + spacing * max(len(text) - 1, 0)


# ---------------------------------------------------------------- overlay PNG
def render_overlay(t, fonts, out_png):
    c = t["colors"]
    v = t["video"]
    img = Image.new("RGBA", (W, H), _rgb(c["bg"]) + (255,))

    header = t.get("header_png")
    if header and os.path.exists(os.path.join(t["dir"], header)):
        # готовая шапка (жасмин, подпись серии, линия) — рисуется целиком из PNG
        band = Image.open(os.path.join(t["dir"], header)).convert("RGBA")
        img.alpha_composite(band, (0, 0))
    else:
        # soft glow at the top
        glow = Image.new("L", (W, 520), 0)
        gd = ImageDraw.Draw(glow)
        gd.ellipse((-200, -420, W + 200, 420), fill=26)
        glow = glow.filter(ImageFilter.GaussianBlur(120))
        layer = Image.new("RGBA", (W, 520), _rgb(c["glow"]) + (0,))
        layer.putalpha(glow)
        img.alpha_composite(layer, (0, 0))

        d = ImageDraw.Draw(img)
        # decorative lines around the label (text itself is drawn by libass)
        if t.get("label"):
            lw = fonts.width("PS Inter SemiBold", 24, t["label"], 24 * 0.32)
            y = 70 + 14
            d.line((W / 2 - lw / 2 - 22 - 56, y, W / 2 - lw / 2 - 22, y), fill=_rgb(c["accent"]) + (153,), width=2)
            d.line((W / 2 + lw / 2 + 22, y, W / 2 + lw / 2 + 22 + 56, y), fill=_rgb(c["accent"]) + (153,), width=2)

    d = ImageDraw.Draw(img)
    # logo medallion with gold ring (and shadow unless disabled)
    logo_path = os.path.join(t["dir"], t["logo"])
    if os.path.exists(logo_path):
        size = int(t.get("logo_size", 150))
        lx, ly = t.get("logo_pos", [60, 128])
        if t.get("logo_shadow", True):
            sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(sh).ellipse((lx, ly + 10, lx + size, ly + size + 10), fill=_rgb(c["accent"]) + (70,))
            img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)))
        logo = Image.open(logo_path).convert("RGBA").resize((size, size), Image.LANCZOS)
        mask = Image.new("L", (size * 4, size * 4), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
        mask = mask.resize((size, size), Image.LANCZOS)
        img.paste(logo, (lx, ly), Image.composite(logo.getchannel("A"), Image.new("L", (size, size), 0), mask))
        d = ImageDraw.Draw(img)
        d.ellipse((lx - 3, ly - 3, lx + size + 2, ly + size + 2), outline=_rgb(c["gold"]), width=3)

    # video window (rectangle), frame and terracotta corners
    x0, y0 = v["x"], v["y"]
    vw_, vh_ = int(v.get("w") or v["size"]), int(v.get("h") or v["size"])
    if t.get("video_frame", not header):
        d.rounded_rectangle((x0 - 4, y0 - 4, x0 + vw_ + 3, y0 + vh_ + 3), radius=6, outline=_rgb(c["line"]), width=2)
        a = _rgb(c["accent"])
        L, k = 40, 3
        for cx, cy, dx, dy in ((x0 - 16, y0 - 16, 1, 1), (x0 + vw_ + 15, y0 - 16, -1, 1),
                               (x0 - 16, y0 + vh_ + 15, 1, -1), (x0 + vw_ + 15, y0 + vh_ + 15, -1, -1)):
            d.line((cx, cy, cx + dx * L, cy), fill=a, width=k)
            d.line((cx, cy, cx, cy + dy * L), fill=a, width=k)
    elif t.get("video_bottom_line"):
        d.line((0, y0 + vh_ + 1, W, y0 + vh_ + 1), fill=_rgb(c["line"]), width=2)

    # decorative lines around the brand line
    if t.get("brand"):
        bw = fonts.width("PS Inter SemiBold", 22, t["brand"], 22 * 0.3)
        by = H - 120 - 13
        d.line((W / 2 - bw / 2 - 18 - 46, by, W / 2 - bw / 2 - 18, by), fill=_rgb(c["line"]), width=2)
        d.line((W / 2 + bw / 2 + 18, by, W / 2 + bw / 2 + 18 + 46, by), fill=_rgb(c["line"]), width=2)

    # transparent window for the video
    hole = Image.new("RGBA", (vw_, vh_), (0, 0, 0, 0))
    img.paste(hole, (x0, y0))
    img.save(out_png)
    return out_png


# ---------------------------------------------------------------- title layout
def split_title(words, fonts, family, px, max_w=790):
    """Split title words into 1–2 balanced lines, shrinking the size if needed."""
    while px > 40:
        text = " ".join(w for w, _ in words)
        if len(words) <= 2 and fonts.width(family, px, text) <= max_w:
            return [words], px
        best = None
        for i in range(1, len(words)):
            a = " ".join(w for w, _ in words[:i])
            b = " ".join(w for w, _ in words[i:])
            wa, wb = fonts.width(family, px, a), fonts.width(family, px, b)
            if max(wa, wb) <= max_w and (best is None or max(wa, wb) < best[0]):
                best = (max(wa, wb), i)
        if best:
            i = best[1]
            return [words[:i], words[i:]], px
        px = int(px * 0.9)
    return [words], px


# Sanskrit in a subtitle: @D{दान} and bare Devanagari in the Devanagari font, @I{dāna} in the IAST colour
RUNS = re.compile(r"@[DI]\{[^}]*\}|[\u0900-\u097F]+(?:\s+[\u0900-\u097F]+)*")


def _runs(text):
    """Split subtitle text into (kind, content): 'd' Devanagari, 'i' IAST markup, '' plain."""
    out, pos = [], 0
    for m in RUNS.finditer(text):
        if m.start() > pos:
            out.append(("", text[pos:m.start()]))
        tok = m.group(0)
        out.append((tok[1].lower(), tok[3:-1]) if tok.startswith("@") else ("d", tok))
        pos = m.end()
    if pos < len(text):
        out.append(("", text[pos:]))
    return out


def _plain(s):
    """The text as the viewer reads it (markup tokens replaced by their content)."""
    return "".join(inner for _, inner in _runs(s))


def _words(text):
    """Words for line wrapping; a Sanskrit markup token counts as one word."""
    return re.findall(r"@[DI]\{[^}]*\}|\S+", text)


def _esc(s):
    """Escape for ASS; Sanskrit markup tokens are left for build_ass to turn into tags."""
    out = []
    for i, part in enumerate(re.split(r"(@[DI]\{[^}]*\})", s)):
        if i % 2 == 0:
            part = part.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", " ")
        out.append(part)
    return "".join(out)


# ---------------------------------------------------------------- subtitles
def wrap_lines(text, max_chars=38):
    """Break a subtitle into lines at a sense boundary (last comma/space near the
    middle) when possible, else at the last space that fits (v2 rule: the line
    break follows the phrase, not the character count)."""
    words, lines, cur = _words(text), [], ""
    for w in words:
        if cur and len(_plain(cur)) + 1 + len(_plain(w)) > max_chars:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    if len(lines) == 2 and "\n" not in text:
        # prefer a comma break near the middle of the pair
        joined = lines[0] + " " + lines[1]
        mid, best = len(lines[0]), -1
        for i, ch in enumerate(joined):
            if ch in ",;:" and abs(i - mid) < abs(best - mid):
                best = i
        if best > 0:
            a, b = joined[:best].strip(), joined[best + 1:].strip()
            if a and b and len(_plain(a)) <= max_chars and len(_plain(b)) <= max_chars:
                lines = [a, b]
    return lines


def _pieces(text, max_chars):
    """Split text at sentence / clause ends so that each piece fits in two lines.
    v2 rule: a finished sentence (.!?…) always closes the subtitle — never merge
    separate sentences into one cue; commas/dashes may merge while they fit."""
    import re as _re
    parts = [x.strip() for x in _re.split(r"(?<=[.!?;:…])\s+|(?<=[,—–])\s+", text) if x.strip()]
    out, cur, cur_final = [], "", False
    for x in parts:
        ends_sentence = x[-1:] in ".!?…"
        cand = (cur + " " + x).strip()
        if cur and (cur_final or len(wrap_lines(cand, max_chars)) > 2):
            out.append(cur)
            cur = x
        else:
            cur = cand
        cur_final = ends_sentence
    if cur:
        out.append(cur)
    final = []
    for x in out:  # a single clause still longer than two lines: split by lines
        ls = wrap_lines(x, max_chars)
        final += [" ".join(ls[i:i + 2]) for i in range(0, len(ls), 2)]
    return final or [""]


def _run_scales(t, whole):
    """Font size multipliers of Sanskrit runs; a line that is wholly a verse line
    (Devanagari or its IAST) takes its own size from the template."""
    sk = t.get("sanskrit") or {}
    return {"d": float(sk.get("dev_scale", 0.95)),
            "i": float(sk.get("iast_line_scale", 0.8)) if whole else 1.0}


def line_fits(line, t, fonts, max_px=W - 140):
    """Pixel width of a subtitle line (Sanskrit runs in their own fonts) within the frame."""
    F, px = t["fonts"], float(t.get("subtitle_px", 54))
    rs = _runs(line)
    sc = _run_scales(t, len(rs) == 1 and rs[0][0] in "di")
    w = 0.0
    for kind, inner in rs:
        if kind == "d":
            w += fonts.width(F["series_hi"], int(round(px * sc["d"])), inner)
        else:
            w += fonts.width(F["subtitle"], int(round(px * sc.get(kind, 1.0))), inner)
    return w <= max_px


def make_cues(chunks, max_chars=38, fits=None, gap=0.04):
    """chunks: [(start, end, text)] -> cues of at most 2 lines, split at sentence/clause ends,
    time shared by length. A text with an explicit line break is shown as written when every
    line fits (fits(line); by default at most max_chars characters). Adjacent cues from the
    same chunk are kept gap seconds apart (v2 rule: no touching cues -> no flicker)."""
    fits = fits or (lambda line: len(_plain(line)) <= max_chars)
    cues = []
    for s, e, text in chunks:
        ls = text.split("\n") if "\n" in text else []
        if 1 < len(ls) <= 2 and all(l.strip() and fits(l.strip()) for l in ls):
            cues.append((s, e, "\\N".join(_esc(l.strip()) for l in ls)))
            continue
        pieces = _pieces(text, max_chars)
        total = sum(len(x) for x in pieces) or 1
        t = s
        for x in pieces:
            dur = (e - s) * len(x) / total
            end = t + dur - (gap if x is not pieces[-1] else 0.0)
            cues.append((t, end, "\\N".join(_esc(l) for l in wrap_lines(x, max_chars))))
            t += dur
    return cues


def _sanskrit(text, t, fonts, sub_size, ink):
    """Sanskrit markup of a cue -> ASS tags: @D{…} and bare Devanagari in the Devanagari
    font, @I{…} in the IAST colour; the rest of the cue returns to the subtitle style."""
    F = t["fonts"]
    px = float(t.get("subtitle_px", 54))
    back = "{\\fn%s\\fs%s\\c%s}" % (F["subtitle"], sub_size, ink)
    lines = []
    for line in text.split("\\N"):
        rs = _runs(line)
        sc = _run_scales(t, len(rs) == 1 and rs[0][0] in "di")
        parts = []
        for kind, inner in rs:
            if kind == "d":
                parts.append("{\\fn%s\\fs%s}%s%s" % (
                    F["series_hi"], fonts.ass_size(F["series_hi"], px * sc["d"]), inner, back))
            elif kind == "i":
                parts.append("{\\fs%s\\c%s}%s%s" % (
                    fonts.ass_size(F["subtitle"], px * sc["i"]), _ass_color((t.get("sanskrit") or {}).get("iast_color", "#8B6F47")),
                    inner, back))
            else:
                parts.append(inner)
        lines.append("".join(parts))
    return "\\N".join(lines)


def _ts(x):
    x = max(0.0, x)
    h, m = int(x // 3600), int(x % 3600 // 60)
    s = x % 60
    return "%d:%02d:%05.2f" % (h, m, s)


def build_ass(t, fonts, title_words, lang, series_text, series_script, cues, duration, out_ass):
    """title_words: [(word, is_accent)], lang: 'en' or 'ru'."""
    c = t["colors"]
    F = t["fonts"]
    ink, acc, muted = _ass_color(c["ink"]), _ass_color(c["accent"]), _ass_color(c["muted"])
    if lang == "ru":
        tf, tfi, tpx, ttop, lh = F["title_ru"], F["title_ru_italic"], 82, 122, 0.96
    else:
        tf, tfi, tpx, ttop, lh = F["title_en"], F["title_en_italic"], 76, 130, 1.04
    tpx = float(t.get("title_px", tpx))
    ttop = float(t.get("title_top", ttop))
    lh = float(t.get("title_lh", lh))
    tx = int(t.get("title_pos", [240, 0])[0])
    lines, tpx = split_title(title_words, fonts, tf, tpx, t.get("title_max_w", 790))
    sub_px = float(t.get("subtitle_px", 54))
    z0, z1 = t["subtitle_zone"]
    sf = F["series_te"] if series_script == "te" else F["series_hi"]

    styles = [
        ("Sub", F["subtitle"], fonts.ass_size(F["subtitle"], sub_px), ink, 5),
        ("Text", F["label"], 20, ink, 7),
    ]
    head = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: %d" % W, "PlayResY: %d" % H,
            "WrapStyle: 2", "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding"]
    for name, font, size, col, al in styles:
        head.append("Style: %s,%s,%s,%s,%s,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,%d,0,0,0,1"
                    % (name, font, size, col, col, al))
    ev = ["", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    ending = t.get("ending") or None
    end = _ts(duration + (float(ending.get("duration_s", 2.5)) + 1 if ending else 1))

    def static(text):
        ev.append("Dialogue: 1,0:00:00.00,%s,Text,,0,0,0,,%s" % (end, text))

    def tag(font, css_px, color, spacing_em=0.0, pos=None, an=7):
        size = fonts.ass_size(font, css_px)
        sp = round(css_px * spacing_em, 2)
        p = "\\pos(%d,%d)" % pos if pos else ""
        return "{\\an%d%s\\fn%s\\fs%s\\fsp%s\\c%s}" % (an, p, font, size, sp, color)

    # label, name line, series and brand
    if t.get("label"):
        static(tag(F["label"], 24, acc, 0.32, (W // 2, 70), 8) + _esc(t["label"]))
    if t.get("who"):
        wpos = t.get("who_pos")
        if wpos:
            static(tag(F["who"], float(t.get("who_px", 26)), _ass_color(t.get("who_color", c["muted"])),
                       float(t.get("who_spacing", 0.14)), (int(wpos[0]), int(wpos[1])), 7) + _esc(t["who"]))
        else:
            static(tag(F["who"], 26, acc, 0.14, (W // 2, 318), 8) + _esc(t["who"]))
    if series_text:
        static(tag(sf, 30, muted, 0, (W // 2, H - 120 - 44), 2) + _esc(series_text))
    static(tag(F["label"], 22, _ass_color(c["ink"], 0x4D), 0.3, (W // 2, H - 120 + 2), 2) + _esc(t["brand"]))

    # title: 1–2 lines, accent word in italic + accent colour
    step = tpx * lh
    for i, line in enumerate(lines):
        parts = []
        for w, is_acc in line:
            if is_acc:
                parts.append("{\\fn%s\\c%s}%s{\\fn%s\\c%s}" % (tfi, acc, _esc(w), tf, ink))
            else:
                parts.append(_esc(w))
        static(tag(tf, tpx, ink, -0.01, (tx, int(ttop + i * step)), 7) + " ".join(parts))

    # subtitles centred in the subtitle zone
    cy = (z0 + z1) // 2
    sub_size = fonts.ass_size(F["subtitle"], sub_px)
    for s, e, text in cues:
        ev.append("Dialogue: 0,%s,%s,Sub,,0,0,0,,{\\an5\\pos(%d,%d)}%s"
                  % (_ts(s), _ts(e), W // 2, cy, _sanskrit(text, t, fonts, sub_size, ink)))

    # optional closing card: devanagari blessing centred on the faded-out video
    ending = t.get("ending") or None
    if ending:
        e_s = float(ending.get("duration_s", 2.5))
        f_ms = int(ending.get("fade_ms", 300))
        efont = ending.get("font") or F["series_hi"]
        esize = fonts.ass_size(efont, float(ending.get("size_px", 130)))
        ecol = _ass_color(ending.get("color", "#B9862F"))
        txt = _esc(ending.get("devanagari", ""))
        # v2 rule: the card never starts sooner than 0.4 s after the last subtitle
        card_start = max(duration, (cues[-1][1] + 0.4) if cues else 0.0)
        ev.append("Dialogue: 0,%s,%s,Sub,,0,0,0,,{\\fad(%d,%d)\\an5\\pos(%d,%d)}{\\fn%s\\fs%s\\c%s}%s"
                  % (_ts(card_start), _ts(card_start + e_s), f_ms, f_ms, W // 2,
                     int(ending.get("center_y", H / 2)), efont, esize, ecol, txt))

    with open(out_ass, "w", encoding="utf-8") as f:
        f.write("\n".join(head + ev) + "\n")
    return out_ass


# ---------------------------------------------------------------- ffmpeg
def probe_size(ffprobe, src):
    out = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height", "-of", "csv=p=0", src],
                         capture_output=True, text=True, check=True).stdout.strip()
    w, h = out.split(",")[:2]
    return int(w), int(h)


def render_short(src, start, end, out_mp4, overlay_png, ass_path, fonts_dir, t,
                 ffmpeg="ffmpeg", ffprobe="ffprobe", crop_x_frac=0.5, crf=20):
    vw, vh = probe_size(ffprobe, src)
    v = t["video"]
    vw_, vh_ = int(v.get("w") or v["size"]), int(v.get("h") or v["size"])
    # кроп: точный регион (окно спикера) или подбор под пропорции окна с якорем по X
    if t.get("crop_rect"):
        cw, ch, cx, cy = (int(round(x)) for x in t["crop_rect"][:4])
        cw = max(2, min(cw, vw - max(cx, 0)))
        ch = max(2, min(ch, vh - max(cy, 0)))
    else:
        aspect = vw_ / vh_
        if vw / vh > aspect:
            cw, ch = int(round(vh * aspect)), vh
        else:
            cw, ch = vw, int(round(vw / aspect))
        anchor = float(t.get("crop_anchor_x", crop_x_frac))
        cx = max(0, min(int(round(anchor * vw - cw / 2)), vw - cw))
        cy = int(round((vh - ch) / 2))
    # убрать табличку Zoom и т.п. до кропа (координаты в исходнике)
    delogo = ""
    if t.get("delogo"):
        dx_, dy_, dw_, dh_ = t["delogo"]
        delogo = "delogo=x=%d:y=%d:w=%d:h=%d," % (dx_, dy_, dw_, dh_)
    bg = t["colors"]["bg"].lstrip("#")

    ending = t.get("ending") or None
    dur = end - start
    if ending:
        e_s = float(ending.get("duration_s", 2.5))
        f_s = float(ending.get("fade_ms", 300)) / 1000.0

    def esc(p):  # ffmpeg filter path escaping (works for Windows paths too)
        return p.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")

    if ending:
        # после контента видео замирает на последнем кадре и растворяется,
        # открывая кремовый фон с карточкой-пожеланием (рисует libass)
        vtail = (",tpad=stop_mode=clone:stop_duration=%.3f,"
                 "format=yuva420p,"
                 "fade=t=out:st=%.3f:d=%.3f:alpha=1" % (e_s, dur, f_s))
        # звук затухает вместе с видео, а не обрывается на карточке
        a_f = max(0.0, float(t.get("audio_fade_s", 0.3)))
        a_head = "[0:a]apad=whole_dur=%.3f" % (dur + e_s)
        if a_f:
            a_head += ",afade=t=out:st=%.3f:d=%.3f" % (max(0.0, dur - a_f), min(a_f, dur))
        a_head += "[a];"
        a_map = "-map", "[a]"
    else:
        vtail = ""
        a_head = ""
        a_map = "-map", "0:a?"

    # вписать кроп в окно; если пропорции не совпали — края размываются (blur-fill)
    if cw / ch > vw_ / vh_:
        fw, fh = vw_, max(2, int(round(vh_ * ch / cw)))
    else:
        fh, fw = vh_, max(2, int(round(vh_ * cw / ch)))
    fc = (
        "[0:v]{delogo}crop={cw}:{ch}:{cx}:{cy},setsar=1[cr];"
        "[cr]split=2[cbg][cfg];"
        "[cbg]scale={vw_}:{vh_},boxblur=16:2[bgb];"
        "[cfg]scale={fw}:{fh}[fgs];"
        "[bgb][fgs]overlay=(W-w)/2:(H-h)/2{vtail}[v];"
        "color=c=0x{bg}:s={W}x{H}:r=25[bgc];"
        "[bgc][v]overlay={vx}:{vy}[base];"
        "[base][1:v]overlay=0:0[ov];"
        "[ov]ass='{ass}':fontsdir='{fd}'[out];"
        "{a_head}"
    ).format(delogo=delogo, cw=cw, ch=ch, cx=cx, cy=cy, vw_=vw_, vh_=vh_, fw=fw, fh=fh,
             bg=bg, W=W, H=H, vx=v["x"], vy=v["y"],
             ass=esc(ass_path), fd=esc(fonts_dir), vtail=vtail, a_head=a_head)
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-ss", "%.3f" % start, "-to", "%.3f" % end, "-i", src,
           "-loop", "1", "-i", overlay_png, "-filter_complex", fc,
           "-map", "[out]", *a_map,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "-shortest", out_mp4]
    subprocess.run(cmd, check=True)
    return out_mp4
