import runpy
import unittest
from pathlib import Path


class LabGuard(unittest.TestCase):
    def test_require_isolated_site(self):
        fixtures = runpy.run_path(str(Path(__file__).parents[1] / 'integration/isapi_lifecycle.py'))['fixtures']
        for auto, endpoint in [(True, '127.0.0.1:8000:'), (False, '*:8000:'), (False, '127.0.0.10:80:')]:
            with self.subTest(auto=auto, endpoint=endpoint):
                row = dict(site='SaltIISProbe', runtime_state='Stopped', settings=dict(server_auto_start=auto),
                           relations=dict(bindings=[dict(endpoint=dict(protocol='http', port=8000,
                               ip_address=endpoint.split(':')[0], host_header=''))]))
                with self.assertRaises(RuntimeError):
                    fixtures({'iis_site.get': lambda name: row}, row['site'])
