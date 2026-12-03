import unittest

from tool_policy import RiskLevel, evaluate_autonomous_tool


class AutonomousPolicyTests(unittest.TestCase):
    def test_safe_read_only_tools_run_without_approval(self):
        self.assertEqual(evaluate_autonomous_tool("get_current_time", {}), RiskLevel.SAFE)
        self.assertEqual(evaluate_autonomous_tool("search_diary_notes", {}), RiskLevel.SAFE)

    def test_mutations_and_unknown_tools_require_approval(self):
        self.assertEqual(evaluate_autonomous_tool("write_file", {"path": "notes.md"}), RiskLevel.NEEDS_APPROVAL)
        self.assertEqual(evaluate_autonomous_tool("not_registered", {}), RiskLevel.NEEDS_APPROVAL)

    def test_arbitrary_execution_and_destructive_tools_are_blocked(self):
        for name in ("run_command", "run_powershell", "run_python_code", "delete_file", "mcp_call_tool"):
            with self.subTest(name=name):
                self.assertEqual(evaluate_autonomous_tool(name, {}), RiskLevel.BLOCKED)


if __name__ == "__main__":
    unittest.main()
