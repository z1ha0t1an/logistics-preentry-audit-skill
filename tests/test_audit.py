from __future__ import annotations

import unittest
from pathlib import Path

from logistics_preentry_audit.cli import run_audit
from logistics_preentry_audit.compare import compare_line_items
from logistics_preentry_audit.models import LineItem
from logistics_preentry_audit.normalization import normalize_decimal, normalize_text


ROOT = Path('/Users/tzh/Projects/logistics-preentry-audit')
MATERIALS_ROOT = ROOT / 'sample file/报关资料'
SAMPLE_PREENTRY = ROOT / 'sample file/报关资料/预录单/BAZUS001172463上海锦语澄电子商务有限公司+30.pdf'
MERGED_PREENTRY = ROOT / 'sample file/报关资料/预录单/BAZUS001172434上海锦语澄电子商务有限公司+198.pdf'


class NormalizationTests(unittest.TestCase):
    def test_normalize_decimal(self) -> None:
        self.assertEqual(normalize_decimal('$1,335.55'), '1335.55')
        self.assertEqual(normalize_decimal('37.50'), '37.5')

    def test_normalize_text(self) -> None:
        self.assertEqual(normalize_text(' G.B.S CO.,LTD. '), normalize_text('g.b.s co.,ltd.'))


class LineItemMatchingTests(unittest.TestCase):
    def test_ambiguous_is_first_class_status(self) -> None:
        pre_item = LineItem('宠物垫', normalize_text('宠物垫'), '10', 'PCS', '5', '50', 'pre-1')
        customs_items = [
            LineItem('宠物垫', normalize_text('宠物垫'), '10', 'PCS', '5', '50', 'cust-1'),
            LineItem('宠物垫', normalize_text('宠物垫'), '10', 'PCS', '5', '50', 'cust-2'),
        ]
        results = compare_line_items([pre_item], customs_items)
        self.assertEqual(results[0].status, 'ambiguous')


class IntegrationTests(unittest.TestCase):
    @unittest.skipUnless(SAMPLE_PREENTRY.exists(), "sample pre-entry fixtures are not available")
    def test_known_good_sample_passes(self) -> None:
        result = run_audit(str(SAMPLE_PREENTRY))
        self.assertIn(result['summary']['status'], {'pass', 'pass_with_warnings'})
        self.assertIn('completion_message', result)
        self.assertIn('【物流预录单核对结果】', result['completion_message'])
        comparisons = {entry['name']: entry['status'] for entry in result['field_comparisons']}
        self.assertEqual(comparisons['iv_no'], 'match')
        self.assertEqual(comparisons['carton_count'], 'match')
        self.assertEqual(comparisons['gross_weight'], 'match')
        self.assertEqual(comparisons['net_weight'], 'match')
        self.assertEqual(comparisons['total_quantity'], 'match')
        self.assertEqual(comparisons['total_amount'], 'match')
        line_statuses = {entry['status'] for entry in result['line_item_comparisons']}
        self.assertTrue(line_statuses.issubset({'matched_exact', 'matched_normalized', 'matched_by_aggregation'}))

    @unittest.skipUnless(MERGED_PREENTRY.exists(), "merged-order sample fixtures are not available")
    def test_merged_order_sample_expands_iv_group(self) -> None:
        result = run_audit(str(MERGED_PREENTRY))
        self.assertEqual(result['summary']['status'], 'pass')
        iv_group_trace = next(step for step in result['resolution_trace'] if step.startswith('iv_group_orders='))
        self.assertIn('BAZUS001172447', iv_group_trace)
        comparisons = {entry['name']: entry['status'] for entry in result['field_comparisons']}
        self.assertEqual(comparisons['carton_count'], 'match')
        self.assertEqual(len(result['line_item_comparisons']), 3)

    @unittest.skipUnless(SAMPLE_PREENTRY.exists(), "sample pre-entry fixtures are not available")
    def test_materials_root_resolves_reference_materials_only(self) -> None:
        result = run_audit(str(SAMPLE_PREENTRY), materials_root=str(MATERIALS_ROOT))
        self.assertIn(result['summary']['status'], {'pass', 'pass_with_warnings'})
        self.assertEqual(Path(result['input_file']).name, SAMPLE_PREENTRY.name)
        self.assertTrue(any(step == f'materials_root={MATERIALS_ROOT}' for step in result['resolution_trace']))
        self.assertTrue(any('customs_search_root=' in step for step in result['resolution_trace']))


if __name__ == '__main__':
    unittest.main()
