import re
import unicodedata
import unittest
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
THREADS = (
    ("Main", "7a61", "7a61", "Message", "2s"),
    ("Atlas", "1e03", "7a61", "Command", "8s"),
    ("Main", "3bd9", "3bd9", "Turn start", "13s"),
    ("Vega", "f091", "7a61", "File change", "4m"),
)
PULSES = ("▂▅█▃", "▅█▃▂", "█▃▂▅", "····")


def cell_width(line):
    # The reference treats ambiguous-width glyphs as single cells.
    return sum(
        0 if unicodedata.combining(char) else
        2 if unicodedata.east_asian_width(char) in {"W", "F"} else 1
        for char in line
    )


class MarkdownPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.markdown = (ROOT / "PANEL.md").read_text(encoding="utf-8")
        cls.blocks = re.findall(r"^```text\n(.*?)\n```$", cls.markdown, re.M | re.S)

    def test_layout_widths(self):
        wide, compact, _, _, minimum = self.blocks
        for width, block in ((60, wide), (32, compact), (24, minimum)):
            for line in block.splitlines():
                with self.subTest(width=width, line=line):
                    self.assertLessEqual(cell_width(line), width)

    def test_wide_and_compact_thread_rows(self):
        wide, compact, *_ = self.blocks
        wide_rows = re.findall(
            r"^\s*([▂▅█▃·]{4}) +(.+?) +(\w{4}) +(\w{4}) +(.+?) +(\w+)$",
            wide, re.M,
        )
        compact_rows = re.findall(
            r"^ *([▂▅█▃·]{4}) +(.+?) +(\w{4}) +(\w+)\n +(\w{4}) · (.+)$",
            compact, re.M,
        )
        self.assertEqual(wide_rows, [
            (pulse, *thread) for pulse, thread in zip(PULSES, THREADS)
        ])
        self.assertEqual(compact_rows, [
            (pulse, name, thread, age, session, item)
            for pulse, (name, thread, session, item, age) in zip(PULSES, THREADS)
        ])

    def test_minimum_has_six_rows_and_one_complete_thread(self):
        minimum = self.blocks[-1].splitlines()
        self.assertEqual(len(minimum), 6)
        self.assertEqual([re.sub(r" +", " ", row.strip()) for row in minimum], [
            "All sessions · 1s",
            "3 recent 1 quiet",
            "▂▅█▃ 1e03 8s",
            "7a61 · Command",
            "2/4 ↑↓ scroll",
            "m motion on",
        ])

    def test_motion_study_and_documented_states(self):
        _, _, motion, states, _ = self.blocks
        rows = motion.splitlines()
        self.assertEqual(rows[0].split(), ["0", "ms", "250", "500", "750", "1000"])
        recent = PULSES[:3] + ("▃▂▅█",)
        expected = [
            [name, thread, *(recent[(index + step) % 4] for step in range(5))]
            for index, (name, thread, *_fields) in enumerate(THREADS[:3])
        ]
        expected.append(["Vega", "f091", *([PULSES[-1]] * 5)])
        self.assertEqual([row.split() for row in rows[1:]], expected)
        self.assertEqual([re.split(r" {2,}", row.strip(), maxsplit=1)
                          for row in states.splitlines()], [
            ["First read", "Reading Codex history…"],
            ["Empty", "No open turns recorded"],
            ["Stale", "Updates paused · last read 18s ago"],
            ["Unavailable", "History unavailable · retrying"],
            ["Too small", "Resize to 24 × 6"],
        ])


class Element:
    def __init__(self, tag, attributes=()):
        self.tag = tag
        self.attributes = dict(attributes)
        self.children = []

    @property
    def text(self):
        return "".join(
            child.text if isinstance(child, Element) else child
            for child in self.children
        )

    def elements(self, tag=None):
        for child in self.children:
            if isinstance(child, Element):
                if tag is None or child.tag == tag:
                    yield child
                yield from child.elements(tag)


class PanelParser(HTMLParser):
    VOID_TAGS = {
        "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
        "meta", "param", "source", "track", "wbr",
    }

    def __init__(self):
        super().__init__()
        self.root = Element("")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        element = Element(tag, attrs)
        self.stack[-1].children.append(element)
        if tag not in self.VOID_TAGS:
            self.stack.append(element)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def classes(element):
    return element.attributes.get("class", "").split()


class BrowserPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "panel.html").read_text(encoding="utf-8")
        parser = PanelParser()
        parser.feed(cls.source)
        parser.close()
        cls.document = parser.root
        cls.css = "\n".join(style.text for style in cls.document.elements("style"))
        cls.css = re.sub(r"/\*.*?\*/", "", cls.css, flags=re.S)

    def test_labeled_views_match_fixture_and_pulse_order(self):
        sections = list(self.document.elements("section"))
        self.assertEqual(len(sections), 2)
        for section, view, width in zip(sections, ("wide", "compact"), (60, 32)):
            with self.subTest(view=view):
                label, = section.elements("h2")
                self.assertEqual(label.text.strip(), f"{view.title()} view · {width} columns")
                self.assertEqual(section.attributes["aria-labelledby"], label.attributes["id"])
                self.assertIn(view, classes(section))
                rows = [
                    node for node in section.elements()
                    if "row" in classes(node) and "columns" not in classes(node)
                ]
                self.assertEqual(len(rows), len(THREADS))
                for index, (row, thread) in enumerate(zip(rows, THREADS)):
                    name, thread_id, session, item, age = thread
                    signal, *fields = [
                        child for child in row.children if isinstance(child, Element)
                    ]
                    expected = [name, thread_id, session, item, age]
                    if view == "compact":
                        expected = [name, thread_id, age, f"{session} · {item}"]
                    self.assertEqual([field.text.strip() for field in fields], expected)
                    pulses = [
                        element for element in row.elements() if "pulse" in classes(element)
                    ]
                    if index < 3:
                        pulse, = pulses
                        phase_classes = ([], ["phase-one"], ["phase-two"])[index]
                        self.assertEqual(classes(pulse), ["pulse", *phase_classes])
                        self.assertEqual(pulse.text, "▂▅█▃▂▅█▃")
                        steady, = [node for node in signal.elements() if "steady" in classes(node)]
                        self.assertEqual(steady.text, "◆")
                    else:
                        self.assertEqual(pulses, [])
                        self.assertIn("quiet-mark", classes(signal))
                        self.assertEqual(signal.text, "····")

    def test_motion_requires_checked_control_and_no_reduction_preference(self):
        motion, = [
            node for node in self.document.elements("input")
            if node.attributes.get("id") == "motion"
        ]
        self.assertEqual(motion.attributes.get("type"), "checkbox")
        label, = [
            node for node in self.document.elements("label")
            if motion in node.elements("input")
        ]
        self.assertEqual(label.text.strip(), "Animate pulses")
        self.assertNotIn("hidden", motion.attributes)
        self.assertNotIn("disabled", motion.attributes)

        media = re.search(
            r"@media\s*\(\s*prefers-reduced-motion\s*:\s*no-preference\s*\)"
            r"\s*\{((?:[^{}]+|\{[^{}]*\})*)\}",
            self.css,
        )
        self.assertIsNotNone(media)
        outside = self.css[:media.start()] + self.css[media.end():]
        self.assertNotRegex(outside, r"\banimation(?:-[\w-]+)?\s*:")
        self.assertRegex(outside, r"\.pulse\s*\{[^{}]*\bdisplay:\s*none\b")
        animation_rules = re.findall(r"([^{}]+)\{([^{}]*)\}", media[1])
        animated, = [(selector.strip(), declarations)
                     for selector, declarations in animation_rules
                     if re.search(r"\banimation(?:-[\w-]+)?\s*:", declarations)]
        selector, declarations = animated
        self.assertEqual(selector, "main:has(#motion:checked) .pulse")
        self.assertRegex(declarations, r"\bdisplay:\s*block\s*;")
        self.assertRegex(declarations, r"\banimation:\s*wave\s+1s\s+steps\(4\)\s+infinite\s*;")
        self.assertRegex(declarations, r"\banimation-delay:\s*var\(--phase,\s*0ms\)\s*;")
        self.assertRegex(outside, r"\.phase-one\s*\{\s*--phase:\s*-250ms\s*;")
        self.assertRegex(outside, r"\.phase-two\s*\{\s*--phase:\s*-500ms\s*;")
        self.assertRegex(outside, r"@keyframes wave\s*\{\s*to\s*\{\s*transform:\s*translateX\(-4ch\)")

    def test_study_has_no_scripts_or_external_resources(self):
        self.assertNotRegex(self.source, r"(?i)(?:https?:)?//[\w.\[]")
        self.assertNotRegex(self.source, r"(?i)@import\b|\burl\s*\(")
        for node in self.document.elements():
            with self.subTest(tag=node.tag, attributes=node.attributes):
                self.assertNotIn(node.tag, {"script", "iframe", "object", "embed", "base", "link"})
                self.assertNotEqual(node.attributes.get("http-equiv", "").lower(), "refresh")
                for name, value in node.attributes.items():
                    self.assertFalse(name.startswith("on"))
                    if name in {"action", "background", "data", "formaction", "href",
                                "ping", "poster", "src", "srcdoc", "srcset", "xlink:href"}:
                        self.assertTrue(value and value.startswith("#"))
