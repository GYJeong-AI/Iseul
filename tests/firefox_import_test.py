"""Preserve both the file and the base URL of the original userChrome.css."""
import json
import os
import unittest

import firefox_theme_test as api
from firefox_payload_test import identity


class Imports(unittest.TestCase):
    def setUp(self):
        self.profile = c = api.Profiles('test_empty_profile')
        c.setUp()
        self.addCleanup(c.doCleanups)
        self.addCleanup(c.tearDown)
        c.c.mkdir()
        (c.p/'outside.css').write_bytes(b'/* outer */')
        (c.c/'local.css').write_bytes(b'/* inner */')
        (c.c/'userChrome.css').write_bytes(b'@import "../outside.css";\n@import "local.css";\n')

    def alias(self):
        c = self.profile
        return c.c / json.loads((c.d/'state.json').read_bytes())['style_alias']

    def test_collision_mode_changes_and_restore(self):
        c = self.profile
        for n in ('','-1','-2'):
            (c.c/f'.iseul-original{n}.css').write_bytes(b'existing sibling')
        original = identity(c.c)
        c.change('glass')
        for mode in ('opaque','alpha','glass'):
            c.change(mode)
            link = self.alias()
            self.assertEqual(link.name,'.iseul-original-3.css')
            self.assertTrue(link.samefile(c.d/'original-chrome/userChrome.css'))
            self.assertIn(f'@import url("{link.name}")', (c.c/'userChrome.css').read_text())
            self.assertTrue((link.parent/'../outside.css').samefile(c.p/'outside.css'))
            self.assertTrue((link.parent/'local.css').samefile(c.d/'original-chrome/local.css'))
            self.assertTrue(c.get()['current'])
            unchanged = identity(c.p)
            self.assertEqual(c.put(mode),{'status':'unchanged'})
            self.assertEqual(identity(c.p),unchanged)
        c.change('remove')
        self.assertEqual(identity(c.c),original)

    def test_retargeted_alias_blocks_writes(self):
        c = self.profile
        c.change('glass')
        review = c.get()
        link = self.alias()
        link.unlink()
        link.symlink_to('../outside.css')
        edited = identity(c.p)
        self.assertEqual(c.get()['issue'],'conflict')
        for mode in ('opaque','remove'):
            self.assertIn('issue',c.put(mode,review))
            self.assertEqual(identity(c.p),edited)
        self.assertEqual(os.readlink(link),'../outside.css')

    def test_collision_after_review_requires_refresh(self):
        c = self.profile
        review=c.get()
        (c.c/'.iseul-original.css').write_bytes(b'later')
        self.assertEqual(c.put('opaque',review),{'issue':'stale'})
        self.assertFalse(c.d.exists())
        self.assertEqual((c.c/'.iseul-original.css').read_bytes(), b'later')

    def test_root_sibling_link_remains_usable(self):
        c=self.profile
        (c.p/'assets').mkdir()
        marker=c.p/'assets/keep.css'
        marker.write_bytes(b'/* sibling */')
        (c.c/'styles').symlink_to('../assets')
        (c.c/'sibling.css').symlink_to('../outside.css')
        (c.c/'here').symlink_to('local.css')
        (c.c/'first').symlink_to('styles/keep.css')
        (c.c/'second').symlink_to('./first')
        (c.c/'alias').symlink_to('./userChrome.css')
        old_css=(c.c/'userChrome.css').read_bytes()
        initial=identity(c.c)
        for mode in ('glass','alpha','opaque','remove'):
            c.change(mode)
            self.assertTrue(marker.samefile(c.c/'styles/keep.css'))
            self.assertTrue(marker.samefile(c.c/'second'))
            self.assertEqual(old_css,(c.c/'alias').read_bytes())
            self.assertTrue((c.c/'sibling.css').samefile(c.p/'outside.css'))
            self.assertTrue((c.c/'here').samefile(c.c/'local.css'))
            if mode!='remove':
                self.assertEqual(c.put(mode),{'status':'unchanged'})
                self.assertEqual(os.readlink(c.d/'original-chrome/styles'),'../assets')
                marker.write_bytes(b'/* edit after install */')
        self.assertEqual(initial,identity(c.c))
        self.assertEqual(marker.read_bytes(),b'/* edit after install */')

    def test_previous_link_proxy_is_a_content_update(self):
        c=self.profile
        (c.c/'shared.css').symlink_to('../outside.css')
        c.change('glass')
        link=c.c/'shared.css'
        # Emulate an old wrapper with the exact same CSS and SVG.
        manifest=c.d/'state.json'
        state=json.loads(manifest.read_bytes())
        state['links']['shared.css']='../.aurora-firefox/original-chrome/shared.css'
        manifest.write_text(json.dumps(state))
        link.unlink()
        link.symlink_to(state['links']['shared.css'])
        self.assertFalse(link.exists())
        self.assertFalse(c.get()['current'])
        c.change('glass')
        self.assertTrue(link.samefile(c.p/'outside.css'))
        self.assertTrue(c.get()['current'])
        c.change('remove')
        self.assertEqual(os.readlink(link),'../outside.css')

    def test_same_name_but_arbitrary_link_in_manifest_rejected(self):
        c=self.profile
        (c.c/'shared.css').symlink_to('../outside.css')
        c.change('glass')
        link=c.c/'shared.css'
        manifest=c.d/'state.json'
        state=json.loads(manifest.read_bytes())
        state['links']['shared.css']='../unrelated'
        manifest.write_text(json.dumps(state))
        link.unlink()
        link.symlink_to('../unrelated')
        edited=identity(c.p)
        self.assertEqual(c.get()['issue'],'conflict')
        self.assertEqual(edited,identity(c.p))

    def test_linked_chrome_uses_original_directory_depth(self):
        c=self.profile
        theme=c.p/'themes'/'custom'
        theme.parent.mkdir()
        c.c.rename(theme)
        c.c.symlink_to('themes/custom')
        (theme.parent/'outside.css').write_bytes(b'different base path')
        (theme/'inside.css').symlink_to('../outside.css')
        for mode in ('glass','opaque','remove'):
            c.change(mode)
            self.assertTrue((c.c/'inside.css').samefile(theme.parent/'outside.css'))
        self.assertEqual(os.readlink(c.c),'themes/custom')

    def test_preserved_source_absent_or_replaced(self):
        c=self.profile
        c.change('glass')
        review=c.get()
        source=c.d/'original-chrome/userChrome.css'
        saved=source.with_suffix('.safe')
        source.rename(saved)
        for case in ('absent','linked'):
            with self.subTest(case=case):
                if case=='linked':source.symlink_to(saved.name)
                current=identity(c.p)
                self.assertEqual(c.get()['issue'],'conflict')
                self.assertEqual(c.put('opaque',review),{'issue':'conflict'})
                self.assertEqual(identity(c.p),current)
        source.unlink()
        saved.rename(source)
        source.write_bytes(b'/* user edit */')
        c.change('remove')
        self.assertEqual((c.c/'userChrome.css').read_bytes(),b'/* user edit */')

    def test_invalid_alias_in_state(self):
        c=self.profile
        c.change('glass')
        manifest=c.d/'state.json'
        data=json.loads(manifest.read_bytes())
        data['style_alias']='../outside.css'
        manifest.write_text(json.dumps(data))
        edited=identity(c.p)
        self.assertEqual(c.get()['issue'],'conflict')
        self.assertEqual(identity(c.p),edited)


if __name__=='__main__':
    unittest.main()
