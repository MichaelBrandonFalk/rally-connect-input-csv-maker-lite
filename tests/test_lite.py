from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from openpyxl import load_workbook
from rally_connect_input_csv_maker.cli import build_parser
from rally_connect_input_csv_maker.mapper import extract_template_fields, load_mapping_rules
from rally_connect_input_csv_maker.mapping_catalog import export_mapping_catalog, build_mapping_catalog
from rally_connect_input_csv_maker.schema import bundled_template_path


class LiteTests(TestCase):
    def test_no_knowledge_base_files_or_options(self):
        root = Path(__file__).resolve().parents[1] / 'src' / 'rally_connect_input_csv_maker'
        self.assertFalse((root / 'knowledge_base').exists())
        self.assertFalse((root / 'knowledge_base.py').exists())
        help_text = build_parser().format_help().lower()
        self.assertNotIn('knowledge-base', help_text)
        self.assertNotIn('connector', help_text)

    def test_readable_export_covers_entire_schema_without_database_sources(self):
        fields = extract_template_fields(bundled_template_path())
        rules = load_mapping_rules()
        rows = build_mapping_catalog(fields, rules, ['External reference', 'VOD ID SKU'])
        self.assertFalse(any('knowledge base' in row['Source'].lower() for row in rows))
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'mappings.xlsx'
            export_mapping_catalog(path, fields, rules, ['External reference', 'VOD ID SKU'])
            book = load_workbook(path)
            self.assertEqual(book.sheetnames, ['Read First', 'Field Guide', 'Source Priority'])
            guide = book['Field Guide']
            self.assertEqual(guide.max_row - 1, len({field.header for field in fields}))
            self.assertEqual(guide['A2'].font.sz, 12)
            self.assertTrue(guide['C2'].alignment.wrap_text)
            self.assertEqual(guide.freeze_panes, 'B2')
            self.assertTrue(guide.auto_filter.ref)
            book.close()
