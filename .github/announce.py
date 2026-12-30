#!/usr/bin/env python3
"""Announces new builds in the Telegram channel. Pass --test builds/<device>.json for a test post."""
import colorsys, html, json, math, os, random, re, subprocess, sys, textwrap, urllib.error, urllib.request, uuid
from datetime import datetime, timezone
from io import BytesIO

from PIL import Image, ImageChops, ImageDraw, ImageFilter

LOGO = "https://raw.githubusercontent.com/Synkaeon/.github/main/profile/Banner.svg"
CHAT = "https://t.me/SynkaeonChat"
SAMPLE = {"oem": "Test", "device": "Test device", "version": "1.0", "size": 2 << 30, "timestamp": 1798459200,
          "filename": "Synkaeon-17.0-20261228-test-1.0-Official.zip", "download": CHAT, "maintainer": "Test"}

# Size of the banner, center of the phone and its ring, and where the text starts.
W, H = 1280, 720
CX, CY, RING = 292, 360, 280
LEFT = 590
FRAMES = 120


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def load(text):
    return (json.loads(text).get("response") or [None])[0]


def with_device(b, codename):
    """Adds the maintainer and device details, which both branches read from cnb."""
    try:
        device = load(git("show", f"origin/cnb:devices/{codename}.json"))
    except subprocess.CalledProcessError:
        device = None
    if not device:
        sys.exit(f"Add devices/{codename}.json to the cnb branch first")
    return {**b, **device}


def accent(phone):
    """The strongest color of the picture, bright enough to glow on the dark background."""
    small = phone.convert("RGBA").resize((48, 48))
    weights = [0.0] * 24
    for r, g, b, a in small.getdata():
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if a > 200:
            weights[int(h * 24) % 24] += s * s * v
    if max(weights) < 20:
        return "#9C92FF"
    r, g, b = colorsys.hsv_to_rgb((weights.index(max(weights)) + 0.5) / 24, 0.75, 1)
    return f"#{int(r * 255):02X}{int(g * 255):02X}{int(b * 255):02X}"


def render(body, defs=""):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}"><defs>{defs}</defs>{body}</svg>'
    png = subprocess.run(["rsvg-convert"], input=svg.encode(), capture_output=True, check=True).stdout
    return Image.open(BytesIO(png)).convert("RGBA")


def layers(b, codename):
    """Draws what doesn't move: the glow behind the streaks, and the phone and text over them."""
    logo = urllib.request.urlopen(LOGO, timeout=30).read().decode()
    logo_defs = re.search(r"<defs>(.*?)</defs>", logo, re.S).group(1)
    paths = "".join(re.findall(r"<path .*?/>", logo, re.S))
    file = f"images/{codename}.webp"
    if not os.path.exists(file):
        subprocess.run(["git", "checkout", "-q", "origin/cnb", "--", file], stderr=subprocess.DEVNULL)
    phone = Image.open(file).convert("RGBA") if os.path.exists(file) else None
    color = accent(phone) if phone else "#9C92FF"

    glow = lambda i, c, o: (f'<radialGradient id="{i}"><stop offset="0" stop-color="{c}" stop-opacity="{o}"/>'
                            f'<stop offset="1" stop-color="{c}" stop-opacity="0"/></radialGradient>')
    back = render(f'<rect width="{W}" height="{H}" fill="#0A0A0F"/>'
                  f'<ellipse cx="{CX - 90}" cy="{CY + 150}" rx="520" ry="430" fill="url(#a)"/>'
                  f'<ellipse cx="{CX + 130}" cy="{CY - 190}" rx="560" ry="420" fill="url(#v)"/>',
                  glow("a", color, 0.42) + glow("v", "#5B4FD6", 0.6))

    names = [n.strip() for n in b["device"].split("/") if n.strip()]
    if " " not in names[0]:
        names[0] = f'{b["oem"]} {names[0]}'
    lines = [(line.rstrip(" -"), "#F4F5FA") for line in textwrap.wrap(names[0], 18)[:2]]
    lines += [(name, "#9C92FF") for name in names[1:3]]
    size = min(76, int(1050 / max(len(line) for line, _ in lines)))
    text, y = "", 338 + size // 2
    for line, fill in lines[:3]:
        text += f'<text x="{LEFT}" y="{y}" font-size="{size}" font-weight="800" fill="{fill}">{html.escape(line)}</text>'
        y += int(size * 1.12)
    by = codename + (f', by {b["maintainer"]}' if b.get("maintainer") else "")
    text += f'<text x="{LEFT}" y="{y + 4}" font-size="30" font-weight="500" fill="#C9CBD8">{html.escape(by)}</text>'
    android = (re.search(r"-(\d+)(\.\d+)?-", b["filename"]) or [0, ""])[1]
    x = LEFT
    for label, solid in ((f'Synkaeon {b["version"]}', True), (f"Android {android}", False)):
        # The slanted edges of the logo.
        width = 54 + 15.5 * len(label)
        shape = f"M{x + 14} 588H{x + width + 14}L{x + width} 640H{x}Z"
        text += (f'<path d="{shape}" fill="{"#9C92FF" if solid else "none"}" stroke="#9C92FF" stroke-width="2"/>'
                 f'<text x="{x + width / 2 + 7}" y="624" font-size="27" font-weight="700" text-anchor="middle" '
                 f'fill="{"#0A0A0F" if solid else "#C9C4FF"}">{html.escape(label)}</text>')
        x += width + 26
    front = render(f'<g transform="translate({LEFT - 6} 116) scale(0.8)">{paths}</g>'
                   f'<g font-family="Inter, Roboto, sans-serif" font-style="italic">{text}</g>', logo_defs)
    if phone:
        # Turned at twice the size, so that its edges stay smooth.
        scale = min(410 / phone.width, 480 / phone.height)
        phone = phone.resize((round(phone.width * scale * 2), round(phone.height * scale * 2)), Image.LANCZOS)
        phone = phone.rotate(5, Image.BICUBIC, expand=True)
        phone = phone.resize((phone.width // 2, phone.height // 2), Image.LANCZOS)
        at = (CX - phone.width // 2, CY - phone.height // 2)
        shadow = Image.new("RGBA", (W, H))
        shadow.paste((0, 0, 0, 170), (at[0] + 6, at[1] + 20), phone.getchannel("A"))
        front = Image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(24)), front)
        front.alpha_composite(phone, at)
    return back.convert("RGB"), front


def frames(b, codename):
    """Streaks flying past the phone and a spark on the ring around it, in a seamless loop."""
    back, front = layers(b, codename)
    dice = random.Random(codename)
    streaks = [(dice.uniform(0, 2 * math.pi), dice.random(), dice.choice((1, 1, 2)), dice.uniform(0.5, 1),
                dice.choice(((156, 146, 255), (244, 245, 250), (91, 79, 214)))) for _ in range(230)]
    # Less light behind the text.
    calm = Image.new("L", (W, 1), 60)
    calm.putdata([max(60, min(255, 255 - (x - LEFT + 60) * 3)) for x in range(W)])
    calm = calm.resize((W, H)).convert("RGB")
    for n in range(FRAMES):
        t = n / FRAMES
        # Drawn at twice the size, so that the lines stay smooth.
        light = Image.new("RGB", (2 * W, 2 * H))
        draw = ImageDraw.Draw(light)
        for angle, start, laps, power, tint in streaks:
            p = (start + laps * t) % 1
            near, far = 150 + 900 * p ** 1.7, 150 + 900 * min(1, p + 0.05) ** 1.7
            fade = power * math.sin(math.pi * p) ** 0.7
            draw.line([(2 * (CX + math.cos(angle) * d), 2 * (CY + math.sin(angle) * d)) for d in (near, far)],
                      tuple(int(c * fade) for c in tint), 2 + round(4 * p))
        box = lambda r: tuple(2 * v for v in (CX - r, CY - r, CX + r, CY + r))
        draw.ellipse(box(RING), outline=(58, 52, 112), width=4)
        head = 360 * t - 60
        for i in range(60):
            k = (i / 59) ** 2
            draw.arc(box(RING + 1), head - 110 + i * 110 / 60, head - 110 + (i + 1.4) * 110 / 60,
                     tuple(int(c * k) for c in (190, 183, 255)), 8)
        a = math.radians(head)
        x, y = 2 * (CX + math.cos(a) * RING), 2 * (CY + math.sin(a) * RING)
        draw.ellipse((x - 14, y - 14, x + 14, y + 14), (255, 255, 255))
        light = ImageChops.multiply(light.resize((W, H), Image.BOX), calm)
        light = ImageChops.add(light, light.resize((W // 4, H // 4)).filter(ImageFilter.GaussianBlur(3)).resize((W, H)))
        frame = ImageChops.add(back, light)
        frame.paste(front, (0, 0), front)
        yield frame


def banner(b, codename):
    """Returns the banner as a video Telegram plays in a loop."""
    ffmpeg = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "30", "-i", "-",
         "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
         "banner.mp4"], stdin=subprocess.PIPE)
    for frame in frames(b, codename):
        ffmpeg.stdin.write(frame.tobytes())
    ffmpeg.stdin.close()
    if ffmpeg.wait():
        sys.exit("Could not make the banner")
    with open("banner.mp4", "rb") as video:
        return video.read()


def announce(path, b, branch, test):
    codename = os.path.basename(path)[:-5]
    b = with_device(b, codename)
    e = lambda key: html.escape(str(b.get(key) or ""))
    link = lambda key: b[key] if str(b.get(key) or "").startswith("http") else None
    android = (re.search(r"-(\d+)(\.\d+)?-", b["filename"]) or [0, ""])[1]
    date = datetime.fromtimestamp(int(b["timestamp"]), timezone.utc)
    apps = "does not include Google Apps" if branch.endswith("vanilla") else "includes Google Apps"
    tag = lambda s: "#" + re.sub(r"\W", "", s)
    caption = f'''{"<b>TEST, please ignore</b>" + chr(10) if test else ""}<b>#Synkaeon {e("version")} | {date:%Y/%m/%d}</b>
For {e("oem")} {e("device")}

<b>Android version:</b> {android}
<b>Synkaeon version:</b> {e("version")}
<b>Size:</b> {int(b["size"]) / 2**30:.2f} GB
<b>Filename:</b> {html.escape(b["filename"].removesuffix(".zip"))}

<b>Note:</b> This build {apps}

#Synkaeon #Android{android} {tag(b["oem"])} {tag(codename)}'''
    rows = [[{"text": "Download", "url": b["download"]}]]
    if os.path.exists(f"changelogs/{codename}.txt"):
        # Link this exact version, so that old posts keep their own changelog.
        sha = git("rev-parse", "HEAD").strip()
        rows[0].append({"text": "Changelog", "url": f"https://raw.githubusercontent.com/"
                        f"{os.environ['GITHUB_REPOSITORY']}/{sha}/changelogs/{codename}.txt"})
    if link("forum"):
        rows.append([{"text": "XDA thread", "url": b["forum"]}])
    if link("paypal"):
        rows.append([{"text": f'Support {b.get("maintainer") or "the maintainer"}', "url": b["paypal"]}])
    rows.append([{"text": "Join the chat", "url": CHAT}])
    fields = {"chat_id": os.environ["TELEGRAM_CHAT"], "caption": caption, "parse_mode": "HTML",
              "reply_markup": json.dumps({"inline_keyboard": rows})}
    edge = uuid.uuid4().hex
    body = b"".join(f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                    for k, v in fields.items())
    body += (f'--{edge}\r\nContent-Disposition: form-data; name="animation"; filename="banner.mp4"\r\n'
             'Content-Type: video/mp4\r\n\r\n').encode() + banner(b, codename) + f"\r\n--{edge}--\r\n".encode()
    api = os.environ.get("TELEGRAM_API", "https://api.telegram.org")
    request = urllib.request.Request(f'{api}/bot{os.environ["TELEGRAM_TOKEN"]}/sendAnimation', body,
                                     {"Content-Type": f"multipart/form-data; boundary={edge}"})
    try:
        urllib.request.urlopen(request, timeout=60).read()
    except urllib.error.HTTPError as error:
        sys.exit(f"Telegram refused {codename}: {error.read().decode()}")
    print("Posted", codename)


def main():
    branch = os.environ.get("GITHUB_REF_NAME", "cnb")
    if sys.argv[1:2] == ["--test"]:
        path = sys.argv[2]
        return announce(path, load(open(path).read()) or SAMPLE, branch, True)
    before = os.environ["BEFORE"]
    for path in git("diff", "--name-only", "--diff-filter=AM", before, "HEAD", "--", "builds/*.json").split():
        new = load(open(path).read())
        try:
            old = load(git("show", f"{before}:{path}"))
        except subprocess.CalledProcessError:
            old = None
        old = old or {}
        if new and not new.get("download"):
            print("No download link yet in", path)
        # Only a newer build counts, or one that just got its download link.
        elif new and (int(new["timestamp"]) > int(old.get("timestamp") or 0) or not old.get("download")):
            announce(path, new, branch, False)
        else:
            print("No new build in", path)


main()
