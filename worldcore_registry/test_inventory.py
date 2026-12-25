import tempfile
import unittest
from pathlib import Path
from worldcore_registry.inventory import submodules, inspect


class RegistryTests(unittest.TestCase):
    def test_parses_gitmodules_without_fetching(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / '.gitmodules').write_text('[submodule "components/example"]\n path = components/example\n url = https://<scrubbed-url-domain>/example.git/n branch = master\n', encoding='utf-8')
            entries = submodules(root)
            self.assertEqual(entries[0]['branch'], 'master')
            self.assertEqual(inspect(root)['modules'][0]['status'], 'not_initialized')


if __name__ == '__main__':
    unittest.main()
