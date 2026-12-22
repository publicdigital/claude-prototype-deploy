"""Run with: python3 -m unittest discover -s tests"""

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent / "plugins/prototypes/skills/publish-prototype/scripts"
sys.path.insert(0, str(SCRIPTS))
import prototype  # noqa: E402

TODAY = date(2026, 12, 22)
BASE = {"name": "Demo", "client": "Internal", "owner": "A Person", "email": "a@example.com"}
# Built from parts so that this file doesn't trip secret scanners.
FAKE_KEYS = {
    "GitHub token": "ghp_" + "a1" * 18,
    "Anthropic or OpenAI key": "sk-" + "ant-" + "b2" * 15,
    "AWS access key": "AKIA" + "Z" * 16,
    "Stripe key": "sk_" + "live_" + "c3" * 12,
    "private key": "-----BEGIN RSA " + "PRIVATE KEY-----",
}


class ScanTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.write("netlify.toml", '[build]\n  publish = "site"\n')
        self.write("site/index.html", "<h1>Hello</h1>")

    def write(self, name, text):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def test_clean_folder(self):
        self.assertEqual(prototype.scan(self.folder), ([], []))

    def test_finds_keys_without_repeating_them(self):
        for label, key in FAKE_KEYS.items():
            self.write("site/app.js", f"\nuse('{key}')")
            problems, _ = prototype.scan(self.folder)
            self.assertEqual(problems, [f"site/app.js:2: possible {label}"])

    def test_finds_hard_coded_secret_but_not_a_setting(self):
        self.write("a.js", 'const apiKey = "' + "q" * 20 + '"')
        self.assertEqual(len(prototype.scan(self.folder)[0]), 1)
        self.write("a.js", "const apiKey = process.env.API_KEY")
        self.assertEqual(prototype.scan(self.folder)[0], [])

    def test_finds_other_ways_of_writing_a_secret(self):
        value = "q7" * 10
        for line in (f'const token = "{value}"', f"apiKey: `{value}`",
                     f"headers.set('Authorization', 'Bearer {value}')"):
            self.write("a.js", line)
            self.assertEqual(len(prototype.scan(self.folder)[0]), 1, line)
        self.write("a.js", "const token = `${prefix}-something-long`; h = `Bearer ${token}`")
        self.assertEqual(prototype.scan(self.folder)[0], [])

    def test_phone_numbers(self):
        for number in ("020 7946 0123", "07700 900123", "+44 7700 900123"):
            self.write("site/a.html", f"<p>Call {number}.</p>")
            self.assertEqual(len(prototype.scan(self.folder)[1]), 1, number)
        self.write("site/a.html", '<path d="M0.123456789012 012,3 4"/> 2026-01-02')
        self.assertEqual(prototype.scan(self.folder), ([], []))

    def test_env_files_anywhere(self):
        self.write("nested/.env.local", "X=1")
        self.assertEqual(len(prototype.scan(self.folder)[0]), 1)

    def test_must_publish_a_subfolder(self):
        for text in ('[build]\n  publish = "."\n', "", '[build]\n  command = "x"\n'):
            self.write("netlify.toml", text)
            self.assertEqual(len(prototype.scan(self.folder)[0]), 1)

    def test_personal_data_is_a_question(self):
        self.write("site/data.json", '{"email": "jo@somewhere.org", "test": "jo@example.com"}')
        problems, questions = prototype.scan(self.folder)
        self.assertEqual((problems, len(questions)), ([], 1))
        self.write("site/data.json", '{"email": "jo@example.com"}')
        self.assertEqual(prototype.scan(self.folder), ([], []))


class RecordTest(unittest.TestCase):
    def new(self, review_by="2027-01-21"):
        return prototype.build_record({}, {**BASE, "review_by": review_by}, TODAY)

    def test_new_record(self):
        record = self.new()
        self.assertEqual((record["created"], record["extensions"]), ("2026-12-22", 0))

    def test_100_day_limit(self):
        self.new("2027-04-01")
        for bad in ("2027-04-02", "2026-12-22", "soon"):
            with self.assertRaises(ValueError):
                self.new(bad)

    def test_saving_a_review_is_not_an_extension(self):
        changes = {"checked": "2026-12-22", "result": "passed", "deploy": "abc"}
        self.assertEqual(prototype.build_record(self.new(), changes, TODAY)["extensions"], 0)

    def test_update_after_the_date_has_passed(self):
        late = date(2027, 2, 1)
        record = prototype.build_record(self.new(), {"result": "passed"}, late)
        self.assertEqual(record["review_by"], "2027-01-21")

    def test_extension_is_counted(self):
        record = prototype.build_record(self.new(), {"review_by": "2027-02-20"}, TODAY)
        self.assertEqual(record["extensions"], 1)

    def test_earlier_date_is_not_an_extension(self):
        record = prototype.build_record(self.new(), {"review_by": "2027-01-01"}, TODAY)
        self.assertEqual(record["extensions"], 0)

    def test_rejects_bad_input(self):
        for changes in ({"email": "nope"}, {"result": "fine"}, {"typo": "x"}, {"extensions": "0"},
                        {"created": "2026-12-01"}):
            with self.assertRaises(ValueError):
                prototype.build_record(self.new(), changes, TODAY)


class OtherTest(unittest.TestCase):
    def test_passwords(self):
        passwords = {prototype.new_password() for _ in range(50)}
        self.assertEqual(len(passwords), 50)
        self.assertTrue(all(len(p) == 24 for p in passwords))

    def test_judge(self):
        self.assertEqual(prototype.judge(401)[0], 0)
        self.assertTrue(prototype.judge(200)[1].startswith("OPEN"))
        self.assertTrue(prototype.judge(302, "https://app.netlify.com/x")[1].startswith("PRIVATE"))
        self.assertEqual(prototype.judge(500)[0], 2)


if __name__ == "__main__":
    unittest.main()
