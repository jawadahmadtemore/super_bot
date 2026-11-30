"""Internet tools service — every function here NEEDS INTERNET.

Free, no-key services only:
  * RDAP (https://rdap.org) for domain / WHOIS info — no key.
  * ip-api.com (free tier, no key) for IP info.
  * api.ipify.org for the public IP.
  * is.gd for URL shortening — no key.
  * image.thum.io for website screenshots — no key.
  * DNS via the system resolver (socket.getaddrinfo).
  * Ping via the system ``ping`` binary (no shell, argument list only).

Nothing here is a paid API. If a free service is down, the function raises
InternetServiceError with a clear message instead of faking a result.
"""
from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
import subprocess
import time
import urllib.parse
from pathlib import Path

import aiohttp

TIMEOUT = aiohttp.ClientTimeout(total=10)
MAX_DOWNLOAD = 5 * 1024 * 1024  # 5 MB cap on fetched pages/screenshots


class InternetServiceError(ValueError):
    """Raised when an internet tool cannot complete (offline / bad input)."""


def _check_url(url: str) -> str:
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    parsed = urllib.parse.urlparse(url)
    if not parsed.netloc or "." not in parsed.netloc:
        raise InternetServiceError("Invalid URL.")
    return url


async def _fetch_json(url: str) -> dict:
    async with aiohttp.ClientSession(timeout=TIMEOUT) as session:
        async with session.get(url) as resp:
            if resp.status != 200:
                raise InternetServiceError(f"Service returned HTTP {resp.status}.")
            return await resp.json(content_type=None)


async def _fetch_bytes(url: str) -> bytes:
    async with aiohttp.ClientSession(timeout=TIMEOUT) as session:
        async with session.get(url) as resp:
            if resp.status != 200:
                raise InternetServiceError(f"Service returned HTTP {resp.status}.")
            data = await resp.read()
    if len(data) > MAX_DOWNLOAD:
        raise InternetServiceError("Download too large.")
    return data


# ---------------------------------------------------------------------- IP
async def ip_info(ip: str) -> dict:
    """Free ip-api.com lookup (no key). Internet required."""
    ip = ip.strip()
    try:
        ipaddress.ip_address(ip)
    except ValueError:
        raise InternetServiceError("Invalid IP address.")
    data = await _fetch_json(f"http://ip-api.com/json/{ip}?fields=status,message,country,countryCode,regionName,city,zip,lat,lon,timezone,isp,org,as")
    if data.get("status") != "success":
        raise InternetServiceError(data.get("message") or "IP lookup failed.")
    return data


async def public_ip() -> str:
    """This device's public IP via api.ipify.org (no key). Internet required."""
    async with aiohttp.ClientSession(timeout=TIMEOUT) as session:
        async with session.get("https://api.ipify.org?format=json") as resp:
            if resp.status != 200:
                raise InternetServiceError(f"ipify returned HTTP {resp.status}.")
            data = await resp.json(content_type=None)
    return data["ip"]


# ---------------------------------------------------------------- DNS / RDAP
def dns_lookup(domain: str) -> list[str]:
    """Resolve a domain with the system resolver. Internet required."""
    domain = domain.strip().lower()
    if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", domain):
        raise InternetServiceError("Invalid domain.")
    try:
        infos = socket.getaddrinfo(domain, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise InternetServiceError(f"Could not resolve {domain}.")
    ips = sorted({info[4][0] for info in infos})
    if not ips:
        raise InternetServiceError(f"No addresses found for {domain}.")
    return ips


async def domain_info(domain: str) -> dict:
    """Domain registration info via free RDAP (rdap.org, no key)."""
    domain = domain.strip().lower()
    if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", domain):
        raise InternetServiceError("Invalid domain.")
    data = await _fetch_json(f"https://rdap.org/domain/{domain}")
    events = {e.get("eventAction"): e.get("eventDate") for e in data.get("events", [])}
    entities = [e.get("vcardArray", [None, []])[1] for e in data.get("entities", [])]
    registrar = ""
    for props in entities:
        for prop in props:
            if prop and prop[0] == "fn":
                registrar = prop[3]
                break
    return {
        "domain": data.get("ldhName", domain),
        "registrar": registrar or "unknown",
        "created": events.get("registration"),
        "expires": events.get("expiration"),
        "last_changed": events.get("last changed"),
        "status": data.get("status", []),
        "nameservers": [ns.get("ldhName") for ns in data.get("nameservers", [])],
    }


async def whois_lookup(domain: str) -> dict:
    """WHOIS via the same free RDAP endpoint (no key, no paid API)."""
    return await domain_info(domain)


# ------------------------------------------------------------------- ping
async def ping_test(host: str, count: int = 3) -> dict:
    """Ping a host with the system ping binary (no shell). Internet required."""
    host = host.strip().lower()
    if not re.fullmatch(r"[a-z0-9.-]+", host):
        raise InternetServiceError("Invalid host.")
    proc = await asyncio.create_subprocess_exec(
        "ping", "-c", str(count), "-W", "3", host,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    out, _err = await proc.communicate()
    text = out.decode("utf-8", "ignore")
    m = re.search(r"(\d+) packets transmitted, (\d+) received", text)
    rtt = re.search(r"rtt min/avg/max/mdev = ([\d.]+)/([\d.]+)/([\d.]+)/", text)
    if not m or int(m.group(2)) == 0:
        raise InternetServiceError(f"No reply from {host}.")
    return {
        "host": host,
        "transmitted": int(m.group(1)),
        "received": int(m.group(2)),
        "loss_pct": round(100 * (1 - int(m.group(2)) / int(m.group(1))), 1),
        "avg_ms": float(rtt.group(2)) if rtt else None,
    }


# ------------------------------------------------------------ HTTP checks
async def http_status(url: str) -> dict:
    """HTTP status of a URL (HEAD, falls back to GET). Internet required."""
    url = _check_url(url)
    async with aiohttp.ClientSession(timeout=TIMEOUT) as session:
        try:
            async with session.head(url, allow_redirects=True) as resp:
                return {"url": str(resp.url), "status": resp.status}
        except aiohttp.ClientError:
            async with session.get(url, allow_redirects=True) as resp:
                return {"url": str(resp.url), "status": resp.status}


async def http_headers(url: str) -> dict:
    """Response headers of a URL. Internet required."""
    url = _check_url(url)
    async with aiohttp.ClientSession(timeout=TIMEOUT) as session:
        async with session.head(url, allow_redirects=True) as resp:
            return {"url": str(resp.url), "status": resp.status,
                    "headers": dict(resp.headers)}


# ---------------------------------------------------------------- QR / bar
def qr_generate(text: str, out: Path) -> Path:
    """Generate a QR code image (local, offline). Needs the `qrcode` lib."""
    try:
        import qrcode
    except ImportError as exc:
        raise InternetServiceError("QR library missing: pip install qrcode[pil]") from exc
    if not text.strip():
        raise InternetServiceError("Nothing to encode.")
    out.parent.mkdir(parents=True, exist_ok=True)
    img = qrcode.make(text.strip())
    img.save(out)
    return out


def qr_read(image: Path) -> str:
    """Decode a QR code from an image (local, offline).

    Tries pyzbar first, then OpenCV's QRCodeDetector if installed.
    If neither is available, raises a clear error — no fake result.
    """
    text = None
    try:
        from pyzbar.pyzbar import decode as _zbar_decode
        from PIL import Image
        codes = _zbar_decode(Image.open(image))
        if codes:
            text = codes[0].data.decode("utf-8", "ignore")
    except ImportError:
        pass
    if text is None:
        try:
            import cv2
            detector = cv2.QRCodeDetector()
            data, _pts, _straight = detector.detectAndDecode(cv2.imread(str(image)))
            if data:
                text = data
        except ImportError:
            pass
    if not text:
        raise InternetServiceError(
            "No QR code found, or no QR reader installed. "
            "Install one with: pip install pyzbar  (needs libzbar0) "
            "or: pip install opencv-python-headless"
        )
    return text


def barcode_generate(text: str, out: Path) -> Path:
    """Generate a Code128 barcode image (local, offline)."""
    try:
        import barcode
        from barcode.writer import ImageWriter
    except ImportError as exc:
        raise InternetServiceError("Barcode library missing: pip install python-barcode") from exc
    text = text.strip()
    if not text or len(text) > 48:
        raise InternetServiceError("Barcode text must be 1-48 characters.")
    out.parent.mkdir(parents=True, exist_ok=True)
    code = barcode.get("code128", text, writer=ImageWriter())
    return Path(code.save(str(out.with_suffix(""))))


# ------------------------------------------------------- URL / web helpers
async def url_shorten(url: str) -> str:
    """Shorten a URL with is.gd (free, no key). Internet required."""
    url = _check_url(url)
    short = await _fetch_bytes(
        "https://is.gd/create.php?format=simple&url=" + urllib.parse.quote(url, safe="")
    )
    result = short.decode("utf-8", "ignore").strip()
    if not result.startswith("https://is.gd/"):
        raise InternetServiceError(f"is.gd error: {result[:120]}")
    return result


async def website_screenshot(url: str, out: Path) -> Path:
    """Screenshot via free image.thum.io (no key). Internet required."""
    url = _check_url(url)
    data = await _fetch_bytes(
        "https://image.thum.io/get/width/1200/crop/800/" + urllib.parse.quote(url, safe="")
    )
    if len(data) < 1000:
        raise InternetServiceError("Screenshot service returned an empty image.")
    out.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(out.write_bytes, data)
    return out


async def website_title(url: str) -> str:
    """Fetch a page and return its <title>. Internet required."""
    url = _check_url(url)
    data = await _fetch_bytes(url)
    text = data.decode("utf-8", "ignore")
    m = re.search(r"<title[^>]*>(.*?)</title>", text, re.IGNORECASE | re.DOTALL)
    if not m:
        raise InternetServiceError("No <title> found on that page.")
    return re.sub(r"\s+", " ", html_unescape(m.group(1))).strip()


def html_unescape(s: str) -> str:
    import html as _html
    return _html.unescape(s)


async def extract_links(url: str) -> list[str]:
    """Fetch a page and return its absolute http(s) links. Internet required."""
    url = _check_url(url)
    data = await _fetch_bytes(url)
    text = data.decode("utf-8", "ignore")
    raw = re.findall(r'href=["\']([^"\']+)["\']', text, re.IGNORECASE)
    links = []
    for href in raw:
        full = urllib.parse.urljoin(url, href.strip())
        if full.startswith(("http://", "https://")) and full not in links:
            links.append(full)
    return links[:100]


# ------------------------------------------------------------------ speed
async def speed_test() -> dict:
    """Internet speed test.

    Uses speedtest-cli if installed; otherwise downloads a 10 MB test file
    from a public CDN and times it (download only). Honest note included:
    results depend on the phone's connection and the free test server.
    """
    try:
        import speedtest  # type: ignore
        st = await asyncio.to_thread(speedtest.Speedtest)
        await asyncio.to_thread(st.get_best_server)
        down = await asyncio.to_thread(st.download) / 1_000_000
        up = await asyncio.to_thread(st.upload) / 1_000_000
        return {"download_mbps": round(down, 2), "upload_mbps": round(up, 2),
                "method": "speedtest-cli",
                "note": "Measured with speedtest-cli against the best server."}
    except ImportError:
        pass
    # Fallback: timed download of a public 10 MB test file.
    test_url = "https://speed.cloudflare.com/__down?bytes=10000000"
    start = time.monotonic()
    try:
        data = await _fetch_bytes(test_url)
    except Exception as exc:
        raise InternetServiceError(
            "Speed test failed. Install speedtest-cli for a full test: pip install speedtest-cli"
        ) from exc
    elapsed = time.monotonic() - start
    mbps = len(data) * 8 / elapsed / 1_000_000 if elapsed > 0 else 0
    return {"download_mbps": round(mbps, 2), "upload_mbps": None,
            "method": "download-timing (Cloudflare 10 MB file)",
            "note": "Download-only estimate; upload not measured in fallback mode. "
                    "For a full test install speedtest-cli."}


# Aliases used by handlers.
generate_qr = qr_generate
generate_barcode = barcode_generate
read_qr = qr_read
ping_host = ping_test
shorten_url = url_shorten
