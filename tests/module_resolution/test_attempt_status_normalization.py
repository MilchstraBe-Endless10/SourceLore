#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Historical CONFIG_MAPPING_CANDIDATE/NO_MATCHING_PATH_RULE attempts are external."""
import sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "content_persistence"))

import module_relation_query as Q


class TestAttemptStatusNormalization(unittest.TestCase):
    def test_no_matching_path_rule_is_external(self):
        self.assertEqual(Q._attempt_status({
            "resolution_state": "CONFIG_MAPPING_CANDIDATE",
            "unresolved_reason": "NO_MATCHING_PATH_RULE",
            "candidate_paths": [],
        }), Q.STATUS_EXTERNAL)

    def test_target_not_in_tree_remains_config_unresolved(self):
        self.assertEqual(Q._attempt_status({
            "resolution_state": "CONFIG_MAPPING_CANDIDATE",
            "unresolved_reason": "TARGET_NOT_IN_TREE",
            "candidate_paths": ["src/a.ts"],
        }), Q.STATUS_CONFIG_UNRESOLVED)


if __name__ == "__main__":
    unittest.main()
