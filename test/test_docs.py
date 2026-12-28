# Check the WizLib 5.0 upgrade guide (docs/upgrading.md) and the docs around
# it: WizLib 4.x's add_args(), handle_vals() and default commands are only
# described in the guide (and the design note, a historical record), the
# guide's links between pages resolve, and the changelog names the protocol
# version that WizLib speaks.

import re
from pathlib import Path
from unittest import TestCase

from wizlib import protocol

ROOT = Path(__file__).parent.parent
DOCS = ROOT / 'docs'
GUIDE = DOCS / 'upgrading.md'

# Where WizLib 4.x's API may still be described
ALLOWED = {GUIDE, DOCS / 'design' / 'app-protocol.md'}
OLD_API = re.compile(r'add_args|handle_vals|default command|dparser', re.I)

LINK = re.compile(r'\]\(([^)\s]*)\)')
HEADING = re.compile(r'^#{1,6}\s+(.*?)\s*$', re.M)
FENCE = re.compile(r'^```.*?^```', re.M | re.S)


def pages():
    """The docs pages, and the other Markdown that users read"""
    found = sorted(DOCS.rglob('*.md'))
    found += [ROOT / 'README.md', ROOT / 'PACKAGE.md']
    found += sorted((ROOT / 'template').rglob('*.md'))
    return found


def anchors(path):
    """The heading ids mdBook gives a page"""
    text = FENCE.sub('', path.read_text())
    ids = set()
    for heading in HEADING.findall(text):
        slug = ''.join(c for c in heading.lower().replace(' ', '-')
                       if c.isalnum() or c in '-_')
        ids.add(slug)
    return ids


class TestDocs(TestCase):

    def test_old_api_only_in_upgrade_guide(self):
        for path in pages():
            if path in ALLOWED:
                continue
            for number, line in enumerate(path.read_text().splitlines(), 1):
                with self.subTest(path=str(path.relative_to(ROOT)),
                                  line=number):
                    self.assertIsNone(OLD_API.search(line), line)

    def test_guide_in_summary(self):
        summary = (DOCS / 'SUMMARY.md').read_text()
        self.assertIn('(upgrading.md)', summary)

    def test_guide_links_resolve(self):
        for page in [GUIDE, DOCS / 'command.md', DOCS / 'wiz-app.md']:
            text = FENCE.sub('', page.read_text())
            for link in LINK.findall(text):
                if link.startswith(('http:', 'https:')):
                    continue
                target, _, anchor = link.partition('#')
                with self.subTest(page=page.name, link=link):
                    path = (page.parent / target) if target else page
                    self.assertTrue(path.is_file())
                    if anchor:
                        self.assertIn(anchor, anchors(path))

    def test_changelog_names_protocol_version(self):
        changelog = (ROOT / 'CHANGELOG.md').read_text()
        self.assertIn(
            f"speaks **version {protocol.VERSION} of the app protocol**",
            changelog)
