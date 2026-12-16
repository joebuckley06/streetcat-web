"""Site rules for streetcatcreative.org. Run: python3 -m unittest discover -s tests -v"""
import codecs
import os
import subprocess
import re
import struct
import unittest
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {".git", ".superpowers", "docs", "tests", "node_modules", "scripts"}


def site_files(exts):
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if name.endswith(exts):
                yield os.path.join(dirpath, name)


def html_files():
    return list(site_files((".html",)))


def read(path):
    with open(os.path.join(ROOT, path) if not os.path.isabs(path) else path, encoding="utf-8") as f:
        return f.read()


class TagCollector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def tags(path):
    p = TagCollector()
    p.feed(read(path))
    return p.tags


class SiteRules(unittest.TestCase):
    def test_legacy_urls_exist(self):
        for rel in ["tikitapa/index.html", "tikitapa/privacy.html", "mondayminute/index.html",
                    "mondayminute/privacy.html", "app-ads.txt", "CNAME", "404.html"]:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, rel)), rel)

    def test_no_forbidden_strings(self):
        forbidden = [codecs.decode(w, "rot13") for w in PRIVATE_ROT13] + ["fonts.googleapis.com", "fonts.gstatic.com"]
        for path in site_files((".html", ".css", ".js")):
            text = read(path).lower()
            for word in forbidden:
                self.assertNotIn(word, text, f"{os.path.relpath(path, ROOT)} contains '{word}'")

    def test_every_img_has_alt(self):
        for path in html_files():
            for tag, attrs in tags(path):
                if tag == "img":
                    self.assertTrue((attrs.get("alt") or "").strip(), f"img without alt in {os.path.relpath(path, ROOT)}: {attrs.get('src')}")

    def test_internal_links_resolve(self):
        for path in html_files():
            for tag, attrs in tags(path):
                for key in ("href", "src"):
                    url = attrs.get(key) or ""
                    if not url.startswith("/") or url.startswith("//"):
                        continue
                    target = url.split("#")[0].split("?")[0]
                    if target in ("", "/"):
                        target = "/index.html"
                    full = os.path.join(ROOT, target.lstrip("/"))
                    ok = os.path.isfile(full) or os.path.isfile(os.path.join(full, "index.html"))
                    self.assertTrue(ok, f"{os.path.relpath(path, ROOT)} links to missing {url}")


PLACE_NAMES = ["coast-joe", "cascades-lake", "coast-sunset", "cascades-peaks", "palm-canyon", "baltic-coast",
               "olympic-lake", "cascades-valley", "tree-sunset", "desert-rocks"]
IMG_DIR = os.path.join(ROOT, "img")


def webp_files():
    for dirpath, _, filenames in os.walk(IMG_DIR):
        for name in filenames:
            if name.endswith(".webp"):
                yield os.path.join(dirpath, name)


def webp_chunks(path):
    """Return the list of top-level RIFF chunk ids in a WebP file (metadata lives in EXIF / 'XMP ' chunks)."""
    with open(path, "rb") as f:
        data = f.read()
    assert data[:4] == b"RIFF" and data[8:12] == b"WEBP", path
    ids, pos = [], 12
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        size = int.from_bytes(data[pos + 4:pos + 8], "little")
        ids.append(cid)
        pos += 8 + size + (size & 1)
    return ids


def webp_size(path):
    """Return (width, height) from a WebP header (VP8, VP8L or VP8X)."""
    with open(path, "rb") as f:
        data = f.read(40)
    assert data[:4] == b"RIFF" and data[8:12] == b"WEBP", path
    chunk = data[12:16]
    if chunk == b"VP8X":
        w = 1 + int.from_bytes(data[24:27], "little")
        h = 1 + int.from_bytes(data[27:30], "little")
    elif chunk == b"VP8 ":
        w, h = struct.unpack("<HH", data[26:30])
        w, h = w & 0x3FFF, h & 0x3FFF
    elif chunk == b"VP8L":
        b = int.from_bytes(data[21:25], "little")
        w, h = (b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1
    else:
        raise AssertionError(f"unknown WebP chunk {chunk} in {path}")
    return w, h


class Images(unittest.TestCase):
    def test_place_photos_complete(self):
        for name in PLACE_NAMES:
            for size in (800, 1600):
                self.assertTrue(os.path.isfile(os.path.join(IMG_DIR, "places", f"{name}-{size}.webp")), f"{name}-{size}")

    def test_images_have_no_metadata(self):
        files = list(webp_files())
        self.assertTrue(files, "no images found")
        for path in files:
            chunks = webp_chunks(path)
            for bad in (b"EXIF", b"XMP "):
                self.assertNotIn(bad, chunks, f"{os.path.relpath(path, ROOT)} has a {bad!r} metadata chunk")

    def test_metadata_check_catches_exif(self):
        # A fake WebP with an EXIF chunk must be reported (guards the check above).
        import tempfile
        payload = b"VP8 " + (4).to_bytes(4, "little") + b"\0" * 4 + b"EXIF" + (4).to_bytes(4, "little") + b"GPS!"
        data = b"RIFF" + (4 + len(payload)).to_bytes(4, "little") + b"WEBP" + payload
        with tempfile.NamedTemporaryFile(suffix=".webp", delete=False) as f:
            f.write(data)
        try:
            self.assertIn(b"EXIF", webp_chunks(f.name))
        finally:
            os.unlink(f.name)

    def test_portrait_photos_upright(self):
        # Shot in portrait; rotation must be baked in because metadata (incl. orientation) is stripped.
        for name in ["cascades-peaks", "palm-canyon", "baltic-coast", "olympic-lake"]:
            w, h = webp_size(os.path.join(IMG_DIR, "places", f"{name}-800.webp"))
            self.assertGreater(h, w, f"{name} is sideways ({w}x{h})")

    def test_image_sizes(self):
        files = list(webp_files())
        self.assertTrue(files, "no images found")
        for path in files:
            limit = 1600 if path.endswith("-1600.webp") else 800
            self.assertLessEqual(max(webp_size(path)), limit, os.path.relpath(path, ROOT))


FONT_FILES = ["fraunces-300", "fraunces-300-italic", "fraunces-500", "inter-400", "inter-600"]


class Styles(unittest.TestCase):
    def test_fonts_self_hosted(self):
        css = read("journal.css")
        for name in FONT_FILES:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "fonts", f"{name}.woff2")), name)
            self.assertIn(f"/fonts/{name}.woff2", css, f"journal.css does not load {name}")
        self.assertIn("@font-face", css)

    def test_reduced_motion_rule(self):
        css = read("journal.css")
        m = re.search(r"@media\s*\(prefers-reduced-motion:\s*reduce\)\s*\{(.*?)\n\}", css, re.S)
        self.assertTrue(m, "no reduced-motion block")
        block = m.group(1)
        self.assertIn(".reveal", block)
        self.assertRegex(block, r"opacity:\s*1")
        self.assertRegex(block, r"transform:\s*none")

    def test_reveal_hidden_only_with_js(self):
        # Content must stay visible if JavaScript does not run.
        css = read("journal.css")
        for m in re.finditer(r"([^{}]*\.reveal[^{}]*)\{([^}]*)\}", css):
            selector, body = m.group(1), m.group(2)
            if re.search(r"opacity:\s*0(?![.\d])", body):
                self.assertIn(".js", selector, f"'{selector.strip()}' hides content without requiring .js")


APP_STORE = "https://apps.apple.com/app/id6767858296"
LINKEDIN = "https://www.linkedin.com/in/jlbuckley"


class HomePage(unittest.TestCase):
    def setUp(self):
        self.html = read("index.html")
        self.tags = tags(os.path.join(ROOT, "index.html"))

    def test_home_sections_in_order(self):
        ids = [a.get("id") for _, a in self.tags if a.get("id")]
        wanted = ["apps", "how-i-build", "about", "contact"]
        found = [i for i in ids if i in wanted]
        self.assertEqual(found, wanted)

    def test_home_links(self):
        for needle in [APP_STORE, 'href="/tikitapa/"', 'href="/about/"', "mailto:contact@streetcatcreative.org"]:
            self.assertIn(needle, self.html)

    def test_home_is_the_studio(self):
        # Resume content lives on /about/, not the studio home page.
        self.assertNotIn('id="aws"', self.html)
        self.assertNotIn("/img/places/coast-joe-", self.html)
        self.assertIn("Meshy", self.html)
        self.assertIn("Mixamo", self.html)

    def test_home_no_unlisted_links(self):
        hrefs = [a.get("href") or "" for t, a in self.tags if t == "a"]
        self.assertFalse([h for h in hrefs if h.startswith("/mondayminute")])

    def test_home_uses_journal(self):
        sheets = [a.get("href") for t, a in self.tags if t == "link" and a.get("rel") == "stylesheet"]
        self.assertEqual(sheets, ["/journal.css"])



class AboutPage(unittest.TestCase):
    def setUp(self):
        self.html = read("about/index.html")
        self.tags = tags(os.path.join(ROOT, "about", "index.html"))

    def test_about_sections_in_order(self):
        ids = [a.get("id") for _, a in self.tags if a.get("id")]
        wanted = ["aws", "places", "contact"]
        self.assertEqual([i for i in ids if i in wanted], wanted)

    def test_about_uses_every_place_photo(self):
        for name in PLACE_NAMES:
            self.assertIn(f"/img/places/{name}-", self.html, name)

    def test_about_links(self):
        for needle in [LINKEDIN, "mailto:contact@streetcatcreative.org", 'href="/#apps"']:
            self.assertIn(needle, self.html)

    def test_about_uses_journal_and_motion(self):
        sheets = [a.get("href") for t, a in self.tags if t == "link" and a.get("rel") == "stylesheet"]
        self.assertEqual(sheets, ["/journal.css"])
        self.assertTrue(any(t == "script" and a.get("src") == "/js/motion.js" for t, a in self.tags))
        self.assertTrue(any(t == "main" for t, _ in self.tags))


class Motion(unittest.TestCase):
    def test_motion_script_loaded(self):
        script_tags = [a for t, a in tags(os.path.join(ROOT, "index.html")) if t == "script" and a.get("src") == "/js/motion.js"]
        self.assertEqual(len(script_tags), 1)
        self.assertIn("defer", script_tags[0])

    def test_motion_respects_reduced_motion(self):
        js = read("js/motion.js")
        check = js.find("prefers-reduced-motion: reduce")
        self.assertGreater(check, -1, "no reduced-motion check")
        listener = js.find("addEventListener")
        observer = js.find("IntersectionObserver(")
        js_class = js.find("classList.add('js')")
        self.assertGreater(listener, check, "listeners must come after the reduced-motion early return")
        self.assertGreater(observer, check, "observer must come after the reduced-motion early return")
        self.assertGreater(js_class, check, "content is hidden only after the reduced-motion check passes")


class OtherPages(unittest.TestCase):
    def test_tikitapa_uses_journal(self):
        path = os.path.join(ROOT, "tikitapa", "index.html")
        t = tags(path)
        sheets = [a.get("href") for tag, a in t if tag == "link" and a.get("rel") == "stylesheet"]
        self.assertEqual(sheets, ["/journal.css"])
        self.assertIn(APP_STORE, read(path))
        shots = [a.get("src") for tag, a in t if tag == "img" and (a.get("src") or "").startswith("/img/apps/")]
        self.assertGreaterEqual(len(shots), 3)
        self.assertIn('href="/tikitapa/privacy.html"', read(path))
        for word in ["Meshy", "Mixamo", "AI image generation"]:
            self.assertIn(word, read(path))

    def test_how_i_build_redirects(self):
        html = read("how-i-build/index.html")
        self.assertRegex(html, r'<meta http-equiv="refresh" content="0; url=/#how-i-build">')
        self.assertIn('<link rel="canonical" href="/#how-i-build">', html)
        self.assertIn('href="/#how-i-build"', html.split("<body", 1)[1])

    def test_mondayminute_support_page(self):
        html = read("mondayminute/support.html")
        self.assertIn('href="/styles.css"', html)
        self.assertIn('href="mailto:contact@streetcatcreative.org"', html)
        self.assertIn('href="/mondayminute/privacy.html#delete"', html)
        self.assertIn("<title>Support — Monday Minute</title>", html)
        self.assertIn('href="/mondayminute/support.html"', read("mondayminute/privacy.html"))

    def test_mondayminute_terms_page(self):
        html = read("mondayminute/terms.html")
        self.assertIn("<title>Terms of Use — Monday Minute</title>", html)
        self.assertIn('href="/styles.css"', html)
        self.assertIn("within 24 hours", html)
        self.assertIn("zero tolerance", html.lower())
        self.assertIn('href="mailto:contact@streetcatcreative.org"', html)
        self.assertIn('href="/mondayminute/privacy.html', html)
        self.assertIn('href="/mondayminute/support.html"', html)
        for rel in ["mondayminute/support.html", "mondayminute/privacy.html"]:
            self.assertIn('href="/mondayminute/terms.html"', read(rel), rel)
        self.assertIn("Report", read("mondayminute/support.html"))

    def test_mondayminute_child_safety_page(self):
        html = read("mondayminute/child-safety.html")
        self.assertIn("<title>Child Safety Standards — Monday Minute</title>", html)
        self.assertIn('href="/styles.css"', html)
        self.assertIn("child sexual abuse and exploitation (CSAE)", html)
        self.assertIn("child sexual abuse material (CSAM)", html)
        self.assertIn("National Center for Missing &amp; Exploited Children", html)
        self.assertIn("report.cybertip.org", html)
        self.assertIn("Report", html)
        self.assertIn('href="mailto:contact@streetcatcreative.org"', html)
        self.assertIn('href="/mondayminute/terms.html"', html)
        self.assertIn('href="/mondayminute/child-safety.html"', read("mondayminute/terms.html"))

    def test_mondayminute_privacy_covers_reports(self):
        html = read("mondayminute/privacy.html")
        self.assertIn("reports a memo, reply or profile", html)
        self.assertIn("including any audio", html)
        self.assertIn("<strong>StreetCat Creative</strong> reviews reports", html)
        self.assertIn("as long as needed to handle the report and keep people safe", html)
        self.assertIn("doesn&#39;t remove reports you made or reports about your content", html)

    def test_privacy_pages_keep_old_styles(self):
        for rel in ["tikitapa/privacy.html", "mondayminute/privacy.html"]:
            self.assertIn('href="/styles.css"', read(rel), rel)


class Polish(unittest.TestCase):
    def test_wide_photos_have_srcset(self):
        for tag, a in tags(os.path.join(ROOT, "index.html")):
            if tag == "img" and (a.get("src") or "").endswith("-1600.webp"):
                self.assertIn("-800.webp 800w", a.get("srcset") or "", a.get("src"))
                self.assertTrue(a.get("sizes"), a.get("src"))

    def test_reduced_motion_stops_hover_zoom(self):
        css = read("journal.css")
        block = re.search(r"@media\s*\(prefers-reduced-motion:\s*reduce\)\s*\{(.*?)\n\}", css, re.S).group(1)
        self.assertRegex(block, r"\.j-tile:hover img\s*\{\s*transform:\s*none")

    def test_print_shows_hidden_content(self):
        css = read("journal.css")
        m = re.search(r"@media\s+print\s*\{(.*?)\n\}", css, re.S)
        self.assertTrue(m, "no print block")
        self.assertIn(".reveal", m.group(1))
        self.assertRegex(m.group(1), r"opacity:\s*1")

    def test_landmarks(self):
        home = tags(os.path.join(ROOT, "index.html"))
        self.assertTrue(any(t == "nav" and a.get("aria-label") for t, a in home))
        for rel in ["index.html", "tikitapa/index.html"]:
            t = tags(os.path.join(ROOT, rel))
            self.assertTrue(any(tag == "main" for tag, _ in t), rel)
            for tag, a in t:
                if "j-shots" in (a.get("class") or ""):
                    self.assertEqual(a.get("role"), "region", rel)
                    self.assertEqual(a.get("tabindex"), "0", rel)

    def test_label_gradient_dark_enough(self):
        css = read("journal.css")
        m = re.search(r"\.j-tile-label\s*\{([^}]*)\}", css)
        alpha = float(re.search(r"rgba\(0,\s*0,\s*0,\s*([.\d]+)\)", m.group(1)).group(1))
        self.assertGreaterEqual(alpha, 0.65)

    def test_no_compiled_files_tracked(self):
        import subprocess
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout
        self.assertNotIn("__pycache__", out)
        self.assertIn("__pycache__/", read(".gitignore"))

    def test_orientation_flips_mirrored(self):
        import struct, subprocess, sys, tempfile
        script = os.path.join(ROOT, "scripts", "exif-orientation.py")

        def fake_jpeg(orient):
            ifd = struct.pack(">H", 1) + struct.pack(">HHIHH", 0x0112, 3, 1, orient, 0) + b"\0\0\0\0"
            tiff = b"MM\0*" + struct.pack(">I", 8) + ifd
            app1 = b"Exif\0\0" + tiff
            return b"\xff\xd8\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1 + b"\xff\xda\0\x02"

        cases = {1: "0 none", 6: "90 none", 2: "0 horizontal", 5: "90 horizontal", 7: "270 horizontal"}
        for orient, want in cases.items():
            with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
                f.write(fake_jpeg(orient))
            try:
                out = subprocess.run([sys.executable, "-I", script, f.name], capture_output=True, text=True).stdout.strip()
            finally:
                os.unlink(f.name)
            self.assertEqual(out, want, f"orientation {orient}")

class CurrentAssets(unittest.TestCase):
    SHOTS = ["tt-pitch", "tt-goal", "tt-club", "tt-knockouts", "tt-league", "tt-unlocked"]
    STEPS = ["lion-concept", "lion-model", "lion-animated", "lion-ingame"]

    def test_current_3d_screenshots_used(self):
        for rel in ["index.html", "tikitapa/index.html"]:
            html = read(rel)
            self.assertNotRegex(html, r"tikitapa-[1-5]-", f"{rel} still shows July screenshots")
            for name in self.SHOTS[:4]:
                self.assertIn(f"/img/apps/{name}-", html, f"{rel} missing {name}")

    def test_character_steps_have_images(self):
        html = read("tikitapa/index.html")
        for name in self.STEPS:
            self.assertIn(f"/img/characters/{name}-", html, name)
        for word in ["ChatGPT", "Gemini", "Meshy", "Mixamo"]:
            self.assertIn(word, html)


if __name__ == "__main__":
    unittest.main()


class VoiceRound2(unittest.TestCase):
    def test_no_highlighted_headline_words(self):
        for rel in ["index.html", "about/index.html"]:
            h1 = re.search(r'<h1 class="j-h1">(.*?)</h1>', read(rel), re.S).group(1)
            self.assertNotIn("<em>", h1, rel)

    def test_home_says_products(self):
        h1 = re.search(r'<h1 class="j-h1">(.*?)</h1>', read("index.html"), re.S).group(1)
        self.assertEqual(h1, "I make products with AI.")

    def test_how_i_build_starts_with_the_idea(self):
        html = read("index.html")
        steps = re.search(r'<section class="j-section" id="how-i-build">.*?<ol class="j-steps[^"]*">(.*?)</ol>', html, re.S).group(1)
        items = re.findall(r"<li[^>]*><b>(.*?)</b>", steps)
        self.assertEqual(len(items), 5)
        self.assertIn("idea", items[0].lower())

    def test_no_current_employer_claim(self):
        for rel in ["index.html", "about/index.html"]:
            text = read(rel).lower()
            for phrase in ["day job", "since 2020", "i'm a senior", "i’m a senior"]:
                self.assertNotIn(phrase, text, f"{rel}: {phrase}")


class VoiceRound3(unittest.TestCase):
    def test_build_tool_is_not_named(self):
        self.assertNotIn("Claude", read("index.html"))
        about = read("about/index.html")
        outside_aws = about.split('id="aws"')[0] + about.split('id="places"')[1]
        self.assertNotIn("Claude", outside_aws)

    def test_data_career_starts_2013(self):
        for rel in ["index.html", "about/index.html"]:
            html = read(rel)
            self.assertIn("since 2013", html, rel)
            self.assertNotIn("11 years", html, rel)


class BetaShots(unittest.TestCase):
    def test_beta_apps_show_screenshots(self):
        html = read("index.html")
        for name in ["nosh-today", "nosh-plan", "mm-week", "mm-group"]:
            self.assertIn(f"/img/apps/{name}-800.webp", html, name)
            self.assertTrue(os.path.isfile(os.path.join(ROOT, f"img/apps/{name}-1600.webp")), name)


class PlaceNames(unittest.TestCase):
    def test_place_labels(self):
        html = read("about/index.html")
        labels = re.findall(r'<figcaption class="j-tile-label">([^<]*)</figcaption>', html)
        self.assertCountEqual(labels, ["Diablo Lake, WA", "Washington Coast", "Phelps Basin, WA", "Palm Canyon, CA",
                                  "Lake Crescent, WA", "Lopez Island, WA", "Bornholm, Denmark", "Palm Springs, CA",
                                  "North Cascades, WA"])

    def test_repeat_photo_removed(self):
        self.assertNotIn("beach-dusk", read("about/index.html"))
        self.assertFalse(os.path.exists(os.path.join(IMG_DIR, "places", "beach-dusk-800.webp")))


# Words that must never be published, stored rot13-encoded so this file does not contain them.
PRIVATE_ROT13 = ["fznegyvaxvat", "bcra gb jbex", "uver zr", "erpehvgre", "wbo frnepu", "$225x", "$300x"]


class PublicRepo(unittest.TestCase):
    # The GitHub repo is public and Pages serves every tracked file, so check all of them.
    def test_no_private_words_in_any_tracked_file(self):
        files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
        words = [codecs.decode(w, "rot13") for w in PRIVATE_ROT13]
        for rel in files:
            if not rel.endswith((".html", ".css", ".js", ".md", ".py", ".sh", ".txt", ".json", ".yml")):
                continue
            text = read(rel).lower()
            for w in words:
                self.assertNotIn(w, text, f"{rel} contains a private word")

    def test_internal_docs_not_tracked(self):
        files = subprocess.run(["git", "ls-files", "docs"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        self.assertEqual(files.strip(), "")


class AwsTense(unittest.TestCase):
    def test_title_not_stated_as_current(self):
        html = read("about/index.html")
        meta = re.search(r'<meta name="description" content="([^"]*)"', html).group(1)
        self.assertNotIn("Engineer", meta)
        self.assertNotIn("My work as a Senior", html)
        self.assertIn("Data and AI tools I built as a Senior Business Intelligence Engineer", html)
