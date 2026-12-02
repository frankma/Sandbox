"""Checks on the site as a whole: every page has a way back to the front page, and the front page's links work."""
import pathlib
import re
import subprocess
from unittest import TestCase

ROOT = pathlib.Path(__file__).resolve().parent
FRONT = ROOT / "index.html"


def pages():
    """Every index.html in the repo except the front page."""
    out = subprocess.check_output(["git", "ls-files", "*index.html"], cwd=ROOT, text=True).split()
    return [ROOT / p for p in out if p != "index.html"]


class TestSite(TestCase):
    def test_every_page_links_back_to_the_front_page(self):
        found = pages()
        self.assertTrue(found)
        for page in found:
            with self.subTest(page=page.relative_to(ROOT)):
                navs = re.findall(r'<nav class="site-home"[^>]*><a href="([^"]+)"[^>]*>All projects</a></nav>',
                                  page.read_text())
                self.assertEqual(len(navs), 1)
                self.assertEqual((page.parent / navs[0]).resolve(), FRONT)

    def test_front_page_links_reach_pages(self):
        links = re.findall(r'<h3><a href="([^"]+)">', FRONT.read_text())
        self.assertTrue(links)
        for href in links:
            with self.subTest(href=href):
                self.assertTrue((ROOT / href / "index.html").is_file())
