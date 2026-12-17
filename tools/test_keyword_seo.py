#!/usr/bin/env python3
"""Additional metadata tests; operate only on temporary copies of the repo."""
import json
import unittest

import test_law_structure as regression
import validate_seo as seo

CHARTER = '國立臺中教育大學學生會組織章程'
CHARTER_ALIAS = '中教大學生會組織章程'
TEST_ID = 'test-keywords-1'


class KeywordTests(unittest.TestCase):
    setUp = regression.Regressions.setUp
    save = regression.Regressions.save
    full = regression.Regressions.full
    build = regression.Regressions.build
    structure = regression.Regressions.structure
    stage = regression.Regressions.stage
    validate = regression.Regressions.validate
    add = regression.Regressions.add
    law = regression.Regressions.law
    page = regression.Regressions.page

    def staged(self, name):
        return seo.Page((self.root/'_site'/name).read_text())

    def schema(self, id):
        return json.loads(self.page(id).ld[0])

    def charter(self):
        return next((r for r in self.data['regulations'] if r.get('title') == CHARTER), None)

    def test_01_home_identity_and_search_titles(self):
        self.full()
        home = self.staged('index.html')
        identity = json.loads(home.ld[0])
        self.assertIn('中教大學生會選委會', identity['alternateName'])
        self.assertIn('中教大選委會', identity['alternateName'])
        self.assertNotIn('中教大學生會', identity['alternateName'])
        self.assertIn('中教大學生會', home.titles[0])
        self.assertEqual(home.h1s, ['首頁'])
        law_index = self.staged('regulations.html')
        self.assertIn('中教大學生會', law_index.titles[0])
        self.assertEqual(law_index.h1s, ['法規專區'])

    def test_02_charter_preserves_title_url_and_accurate_alias(self):
        r = self.charter()
        if r is None:
            r = regression.row(TEST_ID, '第一章　總則\n第一條\n測試條文')
            r['title'] = CHARTER
            self.add(r)
        self.full()
        p = self.page(r['id'])
        s = self.schema(r['id'])
        self.assertEqual(p.titles,[CHARTER+'｜'+seo.ORG])
        self.assertEqual(p.h1s,[CHARTER])
        self.assertIn(CHARTER_ALIAS,p.descriptions[0])
        self.assertEqual(s['mainEntity']['alternateName'],CHARTER_ALIAS)
        self.assertEqual(''.join(p.bodies[0]),r['content'])

    def test_03_new_law_version_and_rename(self):
        r = regression.row(TEST_ID,'第一條\n原條文')
        r['title']='國立臺中教育大學學生會測試法'
        self.add(r)
        self.full()
        a = self.schema(TEST_ID)
        self.assertEqual(a['mainEntity']['alternateName'],'中教大學生會測試法')
        self.assertEqual(a['mainEntity']['version'],'TEST')
        r['version']='修正版本 2'
        r['title']='國立臺中教育大學學生會修正測試法'
        r['content']='第一條\n新條文'
        self.save()
        self.full()
        b = self.schema(TEST_ID)
        self.assertEqual(a['url'],b['url'])
        self.assertEqual(b['mainEntity']['version'],r['version'])
        self.assertEqual(b['mainEntity']['alternateName'],'中教大學生會修正測試法')
        self.assertIn('新條文',b['description'])
        self.assertNotIn('原條文',b['description'])

    def test_04_fact_determination_no_misleading_lawmaker(self):
        r = regression.row(TEST_ID,'主文\n測試案件\n理由\n測試理由',True)
        self.add(r)
        self.full()
        s = self.schema(TEST_ID)
        self.assertEqual(s['mainEntity']['genre'],'事實認定案')
        self.assertEqual(s['mainEntity']['@type'],'CreativeWork')
        self.assertNotIn('publisher',s['mainEntity'])
        self.assertNotIn('author',s['mainEntity'])
        self.assertNotIn('datePublished',s['mainEntity'])
        self.assertEqual(s['publisher']['name'],seo.ORG)

    def test_05_withdraw_charter_removes_promise_and_page(self):
        r = self.charter()
        if r is None:
            r = regression.row(TEST_ID,'第一條\n測試')
            r['title']=CHARTER
            self.add(r)
        self.full()
        self.assertIn(CHARTER_ALIAS,self.staged('index.html').descriptions[0])
        self.data['regulations']=[doc for doc in self.data['regulations'] if doc.get('title')!=CHARTER]
        self.save()
        self.full()
        for name in ('index.html','regulations.html'):
            self.assertNotIn(CHARTER_ALIAS,self.staged(name).descriptions[0])
        self.assertFalse(self.law(r['id']).exists())
        self.assertNotIn(r['id'],(self.root/'_site/sitemap.txt').read_text())

    def test_06_script_boundary_and_document_text_safety(self):
        bad='</script><script>alert(1)</script>&"'
        r=regression.row(TEST_ID,'第一條\n'+bad)
        r['title']='測試法 '+bad
        r['version']=bad
        self.add(r)
        self.full()
        raw=self.law(TEST_ID).read_text()
        self.assertNotIn('<script>alert(1)</script>',raw)
        self.assertEqual(self.schema(TEST_ID)['mainEntity']['version'],bad)
        self.assertEqual(''.join(self.page(TEST_ID).bodies[0]),r['content'])

    def test_07_validator_rejects_wrong_document_metadata(self):
        r=regression.row(TEST_ID,'第一條\n正式文本')
        self.add(r)
        self.full()
        p=self.root/'_site/regulations'/f'{TEST_ID}.html'
        before=p.read_text()
        p.write_text(before.replace('"version":"TEST"','"version":"WRONG"'))
        with self.assertRaises(ValueError):
            self.validate()
        p.write_text(before)
        self.validate()

if __name__=='__main__':
    unittest.main(verbosity=2)
