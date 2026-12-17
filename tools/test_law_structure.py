#!/usr/bin/env python3
"""Regression suite. Uses a temporary copy; never writes live public.json or site."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import structure_laws as structure
import validate_seo as seo

ROOT = Path(__file__).resolve().parents[1]
LAW_ID = 'test-law-0001'
DECISION_ID = 'test-decision-0001'

def run(root, script, *args):
    result = subprocess.run([sys.executable, str(root/'tools'/script), *args],
                            cwd=root, text=True, capture_output=True)
    if result.returncode:
        raise AssertionError(result.stdout + result.stderr)
    return result.stdout

def row(id, content, decision=False):
    return {'id': id, 'title': '測試事實認定書' if decision else '測試學生自治法',
            'category': '事實認定案' if decision else '自治法律',
            'categoryId': 'test-category', 'version': 'TEST', 'url': '', 'content': content}

class Regressions(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for folder in ('tools', 'assets', 'data'):
            shutil.copytree(ROOT/folder, self.root/folder, ignore=shutil.ignore_patterns('__pycache__'))
        for file in ('regulation.html','announcement.html'):
            shutil.copy2(ROOT/file, self.root/file)
        for file in ROOT.glob('google*.html'):
            shutil.copy2(file, self.root/file.name)
        self.source = self.root/'data/public.json'
        self.data = json.loads(self.source.read_bytes())

    def save(self):
        self.source.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding='utf-8')

    def build(self):
        run(self.root, 'build_seo.py')

    def structure(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return structure.process(self.root)

    def stage(self):
        run(self.root, 'stage_site.py', '_site')

    def validate(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return seo.validate(self.root)

    def full(self):
        before = self.source.read_bytes()
        self.build()
        stats = self.structure()
        self.stage()
        result = self.validate()
        self.assertEqual(self.source.read_bytes(), before)
        return stats, result

    def law(self, id):
        return self.root/'regulations'/f'{id}.html'

    def page(self, id):
        return seo.Page(self.law(id).read_bytes().decode('utf-8'))

    def add(self, *rows):
        self.data['regulations'].extend(rows)
        self.save()

    def test_01_current_public_baseline_and_no_unrelated_changes(self):
        original = self.source.read_bytes()
        self.build()
        main = {p.name:p.read_bytes() for p in self.root.glob('*.html')}
        mapfiles = {name:(self.root/name).read_bytes() for name in ('sitemap.xml','sitemap.txt','assets/seo-links.js')}
        announcement = {p.name:p.read_bytes() for p in (self.root/'announcements').glob('*.html')}
        self.assertEqual(self.structure()['fallback'], 0)
        self.assertEqual(main, {p.name:p.read_bytes() for p in self.root.glob('*.html')})
        self.assertEqual(announcement, {p.name:p.read_bytes() for p in (self.root/'announcements').glob('*.html')})
        self.assertEqual(mapfiles, {name:(self.root/name).read_bytes() for name in mapfiles})
        self.stage()
        r = self.validate()
        self.assertEqual(r['detail_pages'], len(self.data['regulations']) + len(self.data['announcements']))
        self.assertEqual(r['urls'], 9 + r['detail_pages'])
        self.assertEqual(original, self.source.read_bytes())

    def test_02_new_law_and_decision(self):
        self.add(row(LAW_ID, '第一章　總則\n第一條\n條文。\n第二條之一\n本文。'),
                 row(DECISION_ID, '案由：測試\n主文\n測試主文。\n理由：\n測試理由。', True))
        s, r = self.full()
        self.assertEqual(s['fallback'], 0)
        self.assertEqual(len(self.page(LAW_ID).headings), 3)
        self.assertEqual(len(self.page(DECISION_ID).headings), 2)
        self.assertEqual(r['urls'], 9+len(self.data['regulations'])+len(self.data['announcements']))
        self.assertIn(LAW_ID, (self.root/'sitemap.xml').read_text())
        self.assertIn(DECISION_ID, (self.root/'sitemap.txt').read_text())

    def test_03_amend_same_id_and_stable_anchor(self):
        item = row(LAW_ID, '第一條\n舊文字\n第二條\n不變')
        self.add(item)
        self.full()
        old = self.page(LAW_ID)
        item['content'] = '第一條\n新文字\n第二條\n不變\n第三條\n新增'
        item['version'] = 'TEST-2'
        self.save()
        self.full()
        new = self.page(LAW_ID)
        self.assertEqual(old.canonicals, new.canonicals)
        self.assertEqual(old.headings, new.headings[:2])
        self.assertNotIn('舊文字', self.law(LAW_ID).read_text())
        self.assertEqual(''.join(new.bodies[0]), item['content'])

    def test_04_withdrawal_removes_all_generated_references(self):
        self.add(row(LAW_ID, '第一條\n測試撤回'), row(DECISION_ID, '主文\n測試撤回', True))
        self.full()
        self.data['regulations'] = [r for r in self.data['regulations'] if r['id'] not in (LAW_ID, DECISION_ID)]
        self.save()
        self.full()
        for id in (LAW_ID, DECISION_ID):
            self.assertFalse(self.law(id).exists())
            self.assertFalse((self.root/'_site/regulations'/f'{id}.html').exists())
            for name in ('sitemap.xml','sitemap.txt','sitemap.html','regulations.html','assets/seo-links.js'):
                self.assertNotIn(id, (self.root/'_site'/name).read_text())

    def test_05_empty_categories_on_clean_checkout(self):
        self.data['regulations'] = []
        self.data['announcements'] = []
        self.save()
        s,r = self.full()
        self.assertEqual(s['anchors'], 0)
        self.assertEqual(r, {'urls':9,'detail_pages':0,'anchors':0})

    def test_06_unrecognized_format_is_byte_identical(self):
        self.add(row(LAW_ID, '【自訂格式】\n● 說明\nA. 空格   保留\n'), row(DECISION_ID, '非標準決議格式\n說明：測試', True))
        self.build()
        before = {id:self.law(id).read_bytes() for id in (LAW_ID, DECISION_ID)}
        s=self.structure()
        self.assertGreaterEqual(s['unstructured'], 2)
        for id,v in before.items():
            self.assertEqual(self.law(id).read_bytes(), v)
        self.stage()
        self.validate()

    def test_07_symbols_crlf_html_and_duplicate_headings(self):
        content = '第一章\t總則\r\n第１條\r\n<p>&amp; "引號" <script>alert(1)</script>　\n\n第一條\n甲\n第一條\n乙\n第２條之１\n丙\n'
        self.add(row(LAW_ID, content))
        self.full()
        page = self.page(LAW_ID)
        self.assertEqual(''.join(page.bodies[0]), content)
        self.assertEqual(len(page.headings), 5)
        self.assertEqual(len(set(page.headings)), 5)
        self.assertNotIn('<script>alert(1)</script>', self.law(LAW_ID).read_text())

    def test_08_render_exception_preserves_one_file_and_continues(self):
        bad, good = row(LAW_ID, '第一條\n模擬渲染錯誤'), row(DECISION_ID, '主文\n其他文件仍處理', True)
        self.add(bad, good)
        self.build()
        original = self.law(LAW_ID).read_bytes()
        render = structure.render
        def failing(content, decision):
            if '模擬渲染錯誤' in content:
                raise RuntimeError('test')
            return render(content, decision)
        with patch.object(structure, 'render', side_effect=failing):
            stats = self.structure()
        self.assertEqual(stats['fallback'], 1)
        self.assertEqual(original, self.law(LAW_ID).read_bytes())
        self.assertEqual(len(self.page(DECISION_ID).headings), 1)
        self.stage()
        self.validate()

    def test_09_render_mismatch_preserves_full_text(self):
        bad = row(LAW_ID, '第一條\n內容應完整')
        self.add(bad)
        self.build()
        original=self.law(LAW_ID).read_bytes()
        render = structure.render
        def corrupt(content, decision):
            if content == bad['content']:
                return '', '<h2 id="law-test">錯誤</h2>', 1
            return render(content, decision)
        with patch.object(structure, 'render', side_effect=corrupt):
            self.assertEqual(self.structure()['fallback'], 1)
        self.assertEqual(self.law(LAW_ID).read_bytes(), original)
        self.stage()
        self.validate()

    def test_10_blank_content_and_summary(self):
        self.add(row(LAW_ID, ''), row(DECISION_ID, '  \n\t ', True))
        self.full()
        self.assertEqual(''.join(self.page(LAW_ID).bodies[0]), '尚無公開內文')
        self.assertEqual(''.join(self.page(DECISION_ID).bodies[0]), '  \n\t ')

    def test_11_validator_rejects_corruption(self):
        self.add(row(LAW_ID, '第一條\n完整內容'))
        self.full()
        file = self.root/'_site/regulations'/f'{LAW_ID}.html'
        before = file.read_bytes().decode('utf-8')
        for altered in (before.replace('完整內容','被竄改'), before.replace('rel="canonical"','rel="alternate"'),
                        before.replace('<head>','<head><meta name="robots" content="noindex">')):
            file.write_text(altered)
            with self.assertRaises(ValueError):
                self.validate()
        file.write_text(before)
        self.validate()
        home = self.root/'_site/index.html'
        original_home = home.read_text()
        home.write_text(original_home.replace('"@type": "Organization"', '"@type": "WrongType"'))
        with self.assertRaises(ValueError):
            self.validate()
        home.write_text(original_home)
        (self.root/'_site/sitemap.txt').write_text('https://example.invalid/\n')
        with self.assertRaises(ValueError):
            self.validate()

    def test_12_bad_export_or_missing_base_is_fatal(self):
        self.build()
        item = self.data['regulations'][0] if self.data['regulations'] else None
        if item:
            self.law(item['id']).unlink()
            with self.assertRaises(FileNotFoundError):
                self.structure()
        self.data['ok'] = False
        self.save()
        with self.assertRaises(ValueError):
            self.structure()

    def test_13_atomic_write_failure_preserves_file(self):
        self.add(row(LAW_ID, '第一條\n測試原子寫入'))
        self.build()
        before = self.law(LAW_ID).read_bytes()
        replace = structure.os.replace
        def blocked(src, target):
            if Path(target) == self.law(LAW_ID):
                raise OSError('simulated failure')
            return replace(src, target)
        with patch.object(structure.os, 'replace', side_effect=blocked):
            self.assertEqual(self.structure()['fallback'], 1)
        self.assertEqual(self.law(LAW_ID).read_bytes(), before)
        self.assertFalse(list((self.root/'regulations').glob('.law-*.tmp')))
        self.stage()
        self.validate()

    def test_14_layout_blocks_preserve_prose_and_distinguish_heading_types(self):
        content = '第一章\t總則\r\n第一條\r\n甲  乙\n\n丙\n第二條之一\n丁\n'
        self.add(row(LAW_ID, content),
                 row(DECISION_ID, '案由：測試\n主文\n甲\n理由\n乙', True))
        self.full()
        source = self.law(LAW_ID).read_bytes().decode('utf-8')
        self.assertIn('class="article-body law-structured"', source)
        self.assertIn('class="law-heading law-heading-chapter"', source)
        self.assertEqual(source.count('class="law-heading law-heading-article"'), 2)
        self.assertIn('<span class="law-text">甲  乙\n\n丙</span>', source)
        self.assertEqual(''.join(self.page(LAW_ID).bodies[0]), content)
        decision = self.law(DECISION_ID).read_text()
        self.assertEqual(decision.count('class="law-heading law-heading-section"'), 2)
        target = self.root/'_site/regulations'/f'{LAW_ID}.html'
        target.write_bytes(source.replace('class="law-text"', 'class="law-text" hidden', 1).encode('utf-8'))
        with self.assertRaises(ValueError):
            self.validate()

if __name__ == '__main__':
    unittest.main(verbosity=2)
