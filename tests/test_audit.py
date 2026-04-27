from __future__ import annotations

import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from shutil import copy2

from logistics_preentry_audit.audit_flow import run_audit
from logistics_preentry_audit.compare import compare_line_items
from logistics_preentry_audit.extractors import extract_document, looks_like_customs_dossier_filename, select_extractor
from logistics_preentry_audit.intake import classify_inbound_file, ingest_inbound_file
from logistics_preentry_audit.models import LineItem
from logistics_preentry_audit.normalization import normalize_decimal, normalize_text


ROOT = Path('/Users/tzh/Projects/logistics-preentry-audit')
MATERIALS_ROOT = ROOT / 'sample file/报关资料'
SAMPLE_PREENTRY = ROOT / 'sample file/报关资料/预录单/BAZUS001172463上海锦语澄电子商务有限公司+30.pdf'
MERGED_PREENTRY = ROOT / 'sample file/报关资料/预录单/BAZUS001172434上海锦语澄电子商务有限公司+198.pdf'
SAMPLE_CUSTOMS_DOSSIER = ROOT / 'sample file/报关资料/4-17 ship  宝通达/JYC2026-4-17-27-13报关资料&申报要素.pdf'
STYLE_ROOT = ROOT / 'materials/各家物流预录单样式汇总'
DASEN_CLASSIC_PREENTRY = STYLE_ROOT / '（大森林）FSHY2602031377.pdf'
DASEN_CLASSIC_ALT_HEADER_PREENTRY = STYLE_ROOT / '（大森林物流）FSHY2604020239-草单.pdf'
TIANYUN_CLASSIC_PREENTRY = STYLE_ROOT / '（天运物流）FBA1944D4MG4-确认指运港美国.pdf'
CHENGLIAN_CLASSIC_PREENTRY = STYLE_ROOT / '（澄联物流）OCSE25110204-301预录单.pdf'
NIUKU_EGLV_PREENTRY = STYLE_ROOT / '（纽酷物流）EGLV143560373555D.pdf'
BAIYUE_LEADING_WEIGHT_PREENTRY = STYLE_ROOT / '（柏悦物流）JYC2025-11-28-115-07报关.pdf'
UNSUPPORTED_STYLE_PREENTRY = STYLE_ROOT / '（大森林）FSHY2602031399-草单-102件更新.pdf'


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
    def test_preentry_extractor_selected_by_unified_entry(self) -> None:
        record, selection = extract_document(SAMPLE_PREENTRY, expected_type='preentry')
        self.assertEqual(selection.profile, 'preentry_bazus_v1')
        self.assertEqual(record.document_profile, 'preentry_bazus_v1')
        self.assertIn('BAZUS001172463', record.order_numbers)

    @unittest.skipUnless(SAMPLE_CUSTOMS_DOSSIER.exists(), "sample customs dossier fixtures are not available")
    def test_customs_dossier_extractor_selected_by_unified_entry(self) -> None:
        record, selection = extract_document(SAMPLE_CUSTOMS_DOSSIER, expected_type='customs_pdf')
        self.assertEqual(selection.profile, 'customs_dossier_v1')
        self.assertEqual(record.document_profile, 'customs_dossier_v1')
        self.assertEqual(record.iv_no, 'JYC2026-4-17-27-13')
        self.assertTrue(looks_like_customs_dossier_filename(SAMPLE_CUSTOMS_DOSSIER))

    def test_customs_invoice_parser_allows_comma_quantity(self) -> None:
        text = "\n".join(
            [
                "INVOICE",
                "宠物垫 1,776 $11.73 $20,832.48",
                "海绵爬梯 300 $10.94 $3,282.00",
                "SALES CONTRACT",
            ]
        )
        from logistics_preentry_audit.parsers import _parse_customs_invoice_items

        items = _parse_customs_invoice_items(text)
        self.assertEqual(
            [(item.raw_name, item.quantity, item.unit_price, item.amount) for item in items],
            [('宠物垫', '1776', '11.73', '20832.48'), ('海绵爬梯', '300', '10.94', '3282')],
        )

    def test_baiyue_parser_keeps_block_local_quantities(self) -> None:
        text = "\n".join(
            [
                "JYC2026-4-30-31-08",
                "纸制或纤维板制盒/箱 2 28.29 26.29",
                "1 9404909000 宠物垫",
                ' 4|0|面料100%涤纶,海绵填充|WOZOKE|48"L x 35"W x 7.5',
                "17.74千克",
                "4个",
                "14.3500",
                "57.40",
                "美元",
                "(1)",
                "2 9404909000 海绵靠垫",
                "8.55千克",
                "12个",
                "3.0300",
                "36.36",
                "美元",
            ]
        )
        from logistics_preentry_audit.parsers import _parse_preentry_baiyue_items

        items = _parse_preentry_baiyue_items(text)
        self.assertEqual(
            [(item.raw_name, item.quantity, item.net_weight, item.unit_price, item.amount) for item in items],
            [('宠物垫', '4', '17.74', '14.35', '57.4'), ('海绵靠垫', '12', '8.55', '3.03', '36.36')],
        )

        from logistics_preentry_audit.parsers import parse_preentry_baiyue

        record = parse_preentry_baiyue(text, "preentry.pdf")
        self.assertEqual((record.carton_count, record.gross_weight, record.net_weight), ("2", "28.29", "26.29"))

    def test_customs_parser_reads_watermarked_packing_totals(self) -> None:
        text = "\n".join(
            [
                "PACKING LIST",
                "TO. M/S.                                                                                            INV NO.:  JYC2026-4-30-31-08",
                "G.B.S CO.,LTD.                                                                                       S/C NO.: JYC2026-4-30-31-08",
                "                             TOTAL:                     VVVVVV2,214    VVVVVV538    7523.50VVVVVV 7352.25VVVV         VVVVVV58.00",
                "                                   宠物垫                                   4              1          18.74         17.74               0.12",
                "INVOICE",
                "TO. M/S.                                                                                  INV NO.:  JYC2026-4-30-31-08",
                "                                   宠物垫                                   4               $14.35           $57.40",
                "                                  海绵靠垫                                  12                $3.03           $36.36",
                "                                  TOTAL:                           VVVVVVVVVV2,214                      VVVVVVVVVVVVVVVUS$25,125.54",
                "SALES CONTRACT",
            ]
        )
        from logistics_preentry_audit.parsers import parse_customs_pdf

        record = parse_customs_pdf(text, "customs.pdf")
        self.assertEqual(record.iv_no, "JYC2026-4-30-31-08")
        self.assertEqual((record.carton_count, record.gross_weight, record.net_weight), ("538", "7523.5", "7352.25"))
        self.assertEqual((record.total_quantity, record.total_amount), ("2214", "25125.54"))
        self.assertEqual((record.line_items[0].gross_weight, record.line_items[0].net_weight), ("18.74", "17.74"))

    def test_baiyue_parser_reads_names_from_later_line(self) -> None:
        text = "\n".join(
            [
                "20260427093538744 20260427093538744 (北仑海关) 1/1",
                "1 9404909000 3101.14千克",
                "981个",
                "10.9900",
                "10781.1900",
                "美元",
                "中国",
                "(CHN)",
                "美国",
                "(USA)",
                "照章征税",
                "(1)",
                "宠物垫",
                "2 6307909000 6.65千克",
                "6个",
                "8.3000",
                "49.8000",
                "美元",
                "(1)",
                "宠物垫布套",
                "征免境内货源地最终目的国(地区)原产国(地区)单价/总价/币制数量及单位商品名称及规格型号商品编号项号",
                "标记唛码及备注",
                "特殊关系确认: 价格影响确认: 支付特许权使用费确认: 公式定价确认: 暂定价格确认: 自报自缴: 水运中转:",
            ]
        )
        from logistics_preentry_audit.parsers import _parse_preentry_baiyue_items

        items = _parse_preentry_baiyue_items(text)
        self.assertEqual(
            [(item.raw_name, item.quantity, item.unit_price, item.amount) for item in items],
            [('宠物垫', '981', '10.99', '10781.19'), ('宠物垫布套', '6', '8.3', '49.8')],
        )

    def test_baiyue_parser_preserves_legacy_leading_quantities(self) -> None:
        text = "\n".join(
            [
                "830.95千克",
                "300个",
                "5963.64千克",
                "1776个",
                "53.35千克",
                "66个",
                "1 9404909000海绵靠垫",
                "Touchutopia|50.8*25.4*15.8cm",
                "3.5700",
                "235.62",
                "美元",
                "2 9404909000宠物垫",
                "11.7300",
                "20832.48",
                "美元",
                "3 6307909000海绵爬梯",
                "10.9400",
                "3282.00",
                "美元",
            ]
        )
        from logistics_preentry_audit.parsers import _parse_preentry_baiyue_items

        items = _parse_preentry_baiyue_items(text)
        self.assertEqual(
            [(item.raw_name, item.quantity, item.net_weight, item.unit_price, item.amount) for item in items],
            [('海绵靠垫', '66', '53.35', '3.57', '235.62'), ('宠物垫', '1776', '5963.64', '11.73', '20832.48'), ('海绵爬梯', '300', '830.95', '10.94', '3282')],
        )

    @unittest.skipUnless(DASEN_CLASSIC_PREENTRY.exists(), "classic style fixtures are not available")
    def test_classic_preentry_parser_reads_dasen_style(self) -> None:
        record, selection = extract_document(DASEN_CLASSIC_PREENTRY, expected_type='preentry')
        self.assertEqual(selection.profile, 'preentry_classic_v1')
        self.assertEqual(record.iv_no, 'JYC2026-2-15-16-07')
        self.assertEqual((record.carton_count, record.gross_weight, record.net_weight), ('399', '5923.78', '5524.78'))
        self.assertEqual((record.total_quantity, record.total_amount), ('2296', '19669.2'))
        self.assertEqual(
            [(item.raw_name, item.quantity, item.net_weight, item.unit_price, item.amount) for item in record.line_items],
            [
                ('海绵靠垫', '72', '47.45', '3', '216'),
                ('宠物垫', '1027', '4090.18', '13.83', '14203.41'),
                ('海绵爬梯', '504', '1257.15', '9.99', '5034.96'),
                ('宠物网球', '693', '130', '0.31', '214.83'),
            ],
        )

    @unittest.skipUnless(DASEN_CLASSIC_ALT_HEADER_PREENTRY.exists(), "classic style fixtures are not available")
    def test_classic_preentry_parser_accepts_alt_header_and_halfwidth_weight_labels(self) -> None:
        record, selection = extract_document(DASEN_CLASSIC_ALT_HEADER_PREENTRY, expected_type='preentry')
        self.assertEqual(selection.profile, 'preentry_classic_v1')
        self.assertEqual(record.iv_no, 'JYC2026-4-13-25')
        self.assertEqual((record.carton_count, record.gross_weight, record.net_weight), ('212', '2658.1', '2446.1'))
        self.assertEqual((record.total_quantity, record.total_amount), ('1062', '6738.3'))

    @unittest.skipUnless(TIANYUN_CLASSIC_PREENTRY.exists(), "classic style fixtures are not available")
    def test_classic_preentry_parser_reads_tianyun_style(self) -> None:
        record, selection = extract_document(TIANYUN_CLASSIC_PREENTRY, expected_type='preentry')
        self.assertEqual(selection.profile, 'preentry_classic_v1')
        self.assertEqual(record.iv_no, 'JYC2025-12-4-118-01')
        self.assertEqual((record.carton_count, record.gross_weight, record.net_weight), ('93', '1378.7', '1267.17'))
        self.assertEqual((record.total_quantity, record.total_amount), ('516', '6171.48'))

    @unittest.skipUnless(CHENGLIAN_CLASSIC_PREENTRY.exists(), "classic style fixtures are not available")
    def test_classic_preentry_parser_reads_chenglian_style(self) -> None:
        record, selection = extract_document(CHENGLIAN_CLASSIC_PREENTRY, expected_type='preentry')
        self.assertEqual(selection.profile, 'preentry_classic_v1')
        self.assertEqual(record.iv_no, 'JYC2025-12-4-116-01')
        self.assertEqual((record.carton_count, record.gross_weight, record.net_weight), ('301', '3919.14', '3618.14'))
        self.assertEqual((record.total_quantity, record.total_amount), ('871', '16381.11'))

    @unittest.skipUnless(NIUKU_EGLV_PREENTRY.exists(), "Baiyue/EGLV style fixtures are not available")
    def test_baiyue_parser_reads_eglv_style_without_filename_company_prefix(self) -> None:
        with TemporaryDirectory() as temp_dir:
            renamed_path = Path(temp_dir) / 'EGLV143560373555D.pdf'
            copy2(NIUKU_EGLV_PREENTRY, renamed_path)
            record, selection = extract_document(renamed_path, expected_type='preentry')
        self.assertEqual(selection.profile, 'preentry_baiyue_v1')
        self.assertEqual(record.iv_no, 'JYC2025-9-4-63-08')
        self.assertEqual((record.carton_count, record.gross_weight, record.net_weight), ('51', '731.13', '603.51'))
        self.assertEqual((record.line_items[0].quantity, record.line_items[0].net_weight), ('213', '603.51'))

    @unittest.skipUnless(BAIYUE_LEADING_WEIGHT_PREENTRY.exists(), "Baiyue leading-weight fixtures are not available")
    def test_baiyue_parser_reads_leading_line_item_weights(self) -> None:
        record, selection = extract_document(BAIYUE_LEADING_WEIGHT_PREENTRY, expected_type='preentry')
        self.assertEqual(selection.profile, 'preentry_baiyue_v1')
        self.assertEqual(
            [(item.quantity, item.net_weight, item.unit_price, item.amount) for item in record.line_items],
            [('766', '1817.73', '12.22', '9360.52'), ('243', '1006.8', '20.26', '4923.18')],
        )

    @unittest.skipUnless(SAMPLE_PREENTRY.exists(), "sample pre-entry fixtures are not available")
    def test_inbound_classification_flags_preentry(self) -> None:
        classification = classify_inbound_file(SAMPLE_PREENTRY)
        self.assertEqual(classification['file_type'], 'preentry_pdf')
        self.assertEqual(classification['action'], 'audit_preentry')

    @unittest.skipUnless(SAMPLE_PREENTRY.exists(), "sample pre-entry fixtures are not available")
    def test_content_classification_flags_preentry_without_known_filename_prefix(self) -> None:
        with TemporaryDirectory() as temp_dir:
            renamed_path = Path(temp_dir) / 'FSHY2604020239-草单.pdf'
            copy2(SAMPLE_PREENTRY, renamed_path)
            classification = classify_inbound_file(renamed_path)
        self.assertEqual(classification['file_type'], 'preentry_pdf')
        self.assertEqual(classification['action'], 'audit_preentry')
        self.assertEqual(classification['profile'], 'preentry_bazus_v1')

    @unittest.skipUnless(DASEN_CLASSIC_PREENTRY.exists(), "classic style fixtures are not available")
    def test_content_classification_routes_classic_preentry_without_known_filename_prefix(self) -> None:
        with TemporaryDirectory() as temp_dir:
            renamed_path = Path(temp_dir) / 'FSHY2602031377.pdf'
            copy2(DASEN_CLASSIC_PREENTRY, renamed_path)
            classification = classify_inbound_file(renamed_path)
        self.assertEqual(classification['file_type'], 'preentry_pdf')
        self.assertEqual(classification['action'], 'audit_preentry')
        self.assertEqual(classification['profile'], 'preentry_classic_v1')

    @unittest.skipUnless(UNSUPPORTED_STYLE_PREENTRY.exists(), "unsupported style fixtures are not available")
    def test_content_classification_keeps_unsupported_preentry_auditable(self) -> None:
        with TemporaryDirectory() as temp_dir:
            renamed_path = Path(temp_dir) / 'FSHY2602031399.pdf'
            copy2(UNSUPPORTED_STYLE_PREENTRY, renamed_path)
            classification = classify_inbound_file(renamed_path)
        self.assertEqual(classification['file_type'], 'preentry_pdf')
        self.assertEqual(classification['action'], 'audit_preentry')
        self.assertEqual(classification['profile'], 'preentry_unsupported_v1')

    @unittest.skipUnless(SAMPLE_CUSTOMS_DOSSIER.exists(), "sample customs dossier fixtures are not available")
    def test_inbound_classification_flags_customs_dossier_from_filename(self) -> None:
        classification = classify_inbound_file(SAMPLE_CUSTOMS_DOSSIER)
        self.assertEqual(classification['file_type'], 'customs_dossier_pdf')
        self.assertEqual(classification['action'], 'store_customs_dossier')

    @unittest.skipUnless(SAMPLE_PREENTRY.exists(), "sample pre-entry fixtures are not available")
    def test_inbound_classification_ignores_appendix_pages(self) -> None:
        with TemporaryDirectory() as temp_dir:
            appendix_path = Path(temp_dir) / 'JYC2026-4-17-27-13报关 103C附加页.pdf'
            copy2(SAMPLE_PREENTRY, appendix_path)
            classification = classify_inbound_file(appendix_path)
        self.assertEqual(classification['action'], 'ignore')

    def test_baiyue_filename_routes_to_baiyue_extractor(self) -> None:
        selection = select_extractor('JYC2026-4-23-30报关 44C.pdf', expected_type='preentry')
        self.assertEqual(selection.profile, 'preentry_baiyue_v1')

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

    @unittest.skipUnless(SAMPLE_PREENTRY.exists(), "sample pre-entry fixtures are not available")
    def test_content_selection_prevents_filename_from_forcing_wrong_parser(self) -> None:
        with TemporaryDirectory() as temp_dir:
            contract_path = Path(temp_dir) / 'JYC2026-4-17-27-13报关 65C.pdf'
            copy2(SAMPLE_PREENTRY, contract_path)
            classification = classify_inbound_file(contract_path)
        self.assertEqual(classification['action'], 'audit_preentry')
        self.assertEqual(classification['profile'], 'preentry_bazus_v1')

    @unittest.skipUnless(SAMPLE_CUSTOMS_DOSSIER.exists(), "sample customs dossier fixtures are not available")
    def test_ingest_inbound_file_stores_customs_dossier(self) -> None:
        runtime_materials_root = ROOT / 'build' / 'test-materials'
        if runtime_materials_root.exists():
            for child in runtime_materials_root.rglob('*'):
                if child.is_file():
                    child.unlink()
            for child in sorted(runtime_materials_root.glob('**/*'), reverse=True):
                if child.is_dir():
                    child.rmdir()
        result = ingest_inbound_file(SAMPLE_CUSTOMS_DOSSIER, materials_root=str(runtime_materials_root))
        self.assertEqual(result['action'], 'store_customs_dossier')
        self.assertEqual(result['status'], 'stored')
        self.assertTrue(Path(result['saved_path']).exists())


if __name__ == '__main__':
    unittest.main()
