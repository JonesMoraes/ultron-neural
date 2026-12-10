import sys
import unittest
from pathlib import Path
from unittest.mock import patch


APP = Path(__file__).resolve().parents[1]
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

import elo_tools
import tool_policy


class ToolPolicyCatalogTests(unittest.TestCase):
    def test_every_registered_tool_is_visible_and_has_a_policy(self):
        catalog = tool_policy.get_capability_catalog({name: False for name in tool_policy.GROUPS})
        registered = {tool.__name__ for tool in elo_tools.get_all_tools()}
        listed = {tool['name'] for tool in catalog['tools']}

        self.assertEqual(listed, registered)
        self.assertGreaterEqual(catalog['total'], 100)
        self.assertNotIn('blocked', catalog['counts'])
        self.assertEqual(catalog['counts']['mcp'], 2)

    def test_each_permission_group_blocks_its_tools_and_restores_them(self):
        all_disabled = {name: False for name in tool_policy.GROUPS}
        catalog = tool_policy.get_capability_catalog(all_disabled)
        with patch('elo_config._read_config_json', side_effect=lambda: {'permissions': current_permissions[0]}):
            current_permissions = [all_disabled]
            for tool in catalog['tools']:
                if tool['group'] in ('local', 'mcp'):
                    continue
                name, group = tool['name'], tool['group']
                denied = tool_policy.check_tool(name)
                self.assertIsNotNone(denied, f'{name} deveria exigir {group}')
                current_permissions = [{**all_disabled, group: True}]
                self.assertIsNone(tool_policy.check_tool(name), f'{name} deveria liberar com {group}')
                current_permissions = [all_disabled]

    def test_each_tool_name_belongs_to_exactly_one_permission_set(self):
        sets = {'SAFE_LOCAL': tool_policy.SAFE_LOCAL, **tool_policy.GROUPS}
        names = list(sets)
        for index, first in enumerate(names):
            for second in names[index + 1:]:
                overlap = sets[first] & sets[second]
                self.assertFalse(overlap, f'{sorted(overlap)} esta em {first} e em {second}')

    def test_unlisted_tool_fails_closed_and_local_safe_tools_stay_available(self):
        self.assertIn('não autorizada', tool_policy.check_tool('unknown_tool').lower())
        self.assertIsNone(tool_policy.check_tool('get_current_time'))


if __name__ == '__main__':
    unittest.main()
