import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

class WebGames(unittest.TestCase):
    def test_policy_additive(self):
        p = load("policy", "scripts/web_policy.py")
        base = {"policies": {"WebsiteFilter": {"Block": ["<all_urls>"], "Exceptions": ["https://example.org/*"]}, "DisableDeveloperTools": True}}
        result = p.extend(base)
        self.assertEqual(result["policies"]["WebsiteFilter"]["Block"], ["<all_urls>"])
        self.assertEqual(base["policies"]["WebsiteFilter"]["Exceptions"], ["https://example.org/*"])
        self.assertTrue(result["policies"]["DisableDeveloperTools"])
        self.assertEqual(p.extend(result), result)
        with self.assertRaises(ValueError):
            p.extend({"policies": {"WebsiteFilter": {"Block": []}}})

    def test_cards(self):
        c = load("catalog", "adega_ui/catalog.py")
        p = load("policy", "scripts/web_policy.py")
        from urllib.parse import urlsplit
        ids = c.PAGES["Party"][-1] + c.PAGES["Cards"][-1]
        self.assertEqual(len(set(ids)), 10)
        for key in ids:
            argv = c.APPS[key][-1]
            self.assertEqual(argv[:-1], [c.RESTRICTED_FIREFOX, "--no-remote", "--kiosk", "--new-window"])
            self.assertIn("https://" + urlsplit(argv[-1]).netloc + "/*", p.EXCEPTIONS)
        self.assertEqual(c.PAGES["Gaming"][-1], ("steam", "lutris", "retroarch"))

if __name__ == "__main__":
    unittest.main()
