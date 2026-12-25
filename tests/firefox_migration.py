#!/usr/bin/python3
"""Real prior adapter -> candidate migration, using only generated homes.

The before build is supplied by the caller. No verified older adapter is
shipped in the candidate's executable or used by default.
"""
import argparse
from pathlib import Path
import os
import tempfile

from firefox_bench import CURRENT, call
from firefox_payload_test import identity


def exercise(previous, candidate, mode, kind):
    with tempfile.TemporaryDirectory(prefix='iseul-adapter-') as td:
        home=Path(td)/'synthetic-migration'
        ini=home/'snap/firefox/common/.mozilla/firefox'
        profile=ini/'firefox.default'
        profile.mkdir(parents=True)
        (ini/'profiles.ini').write_text('[Profile0]\nName=이전 확인\nIsRelative=1\nPath=firefox.default\n')
        chrome=profile/'chrome'
        state=profile/'.aurora-firefox'
        user=profile/'user.js'
        prefs=profile/'prefs.js'
        prefs.write_bytes(b'user_pref("unrelated",true);\n')
        original=b'// prior setting\r\nuser_pref("example.old",true);\r\n'
        extra=b'// after installing\nuser_pref("example.new",42);\n'
        if kind!='empty':
            user.write_bytes(original)
            if kind=='relative':
                (profile/'local-style').mkdir()
                chrome.symlink_to('local-style')
            else:
                chrome.mkdir()
            (chrome/'userChrome.css').write_bytes(b'/* original local CSS */\n')
            (chrome/'userContent.css').write_bytes(b'/* leave this alone */\n')
            (chrome/'assets').mkdir()
            (chrome/'assets/other').write_bytes(b'other')
            if kind=='chain':
                (profile/'shared').mkdir()
                (profile/'shared/style.css').write_bytes(b'/* shared */')
                (chrome/'styles').symlink_to('../shared')
                (chrome/'indirect.css').symlink_to('styles/style.css')
            inode=chrome.lstat().st_ino
        def review(adapter):
            data,_=call(home,adapter)
            assert len(data['profiles'])==1 and data['skipped']==0
            p=data['profiles'][0]
            assert p['path']==str(profile) and 'issue' not in p,p
            return p
        def apply(adapter,item,action,expected='changed'):
            r,_=call(home,adapter,dict(mode=action,path=item['path'],stamp=item['stamp']))
            assert r==dict(status=expected),r
        apply(previous,review(previous),mode)
        before=review(previous)
        assert before['mode']==mode
        if kind!='empty':
            with user.open('ab') as stream:stream.write(extra)
            with (chrome/'assets/other').open('ab') as stream:stream.write(b'-edited')
        current=review(candidate)
        assert current['mode']==mode and current['version']==before['version']
        assert not current['current'] and current['can_apply']
        old_css=(chrome/'aurora/modules/top.css').read_bytes()
        apply(candidate,current,mode)
        new=review(candidate)
        assert new['current'] and new['mode']==mode and new['version']==before['version']
        assert old_css!=(chrome/'aurora/modules/top.css').read_bytes()
        assert old_css==next(state.glob('update-*/previous-chrome/aurora/modules/top.css')).read_bytes()
        if kind=='empty':
            assert review(previous)['mode']==mode
        else:
            # The original adapter cannot verify a new alias and must not
            # update that layout in place. Verify a downgrade through restore.
            legacy=call(home,previous)[0]['profiles'][0]
            assert legacy.get('issue')=='conflict'
            previous_tree=identity(profile)
            denial=call(home,previous,dict(path=str(profile),mode='remove',stamp=before['stamp']))[0]
            assert 'issue' in denial and identity(profile)==previous_tree
            if kind=='chain':
                assert (chrome/'indirect.css').samefile(profile/'shared/style.css')
        files=identity(profile)
        apply(candidate,new,mode,'unchanged')
        assert identity(profile)==files
        if kind!='empty':
            # Old Aurora manifests had no digest of the original user.js.
            # A real update must start protecting those bytes too.
            backup=state/'original-user.js'
            assert backup.read_bytes()==original
            backup.write_bytes(original.replace(b'old',b'xyz'))
            issue=call(home,candidate)[0]['profiles'][0].get('issue')
            assert issue=='conflict',('unnoticed edit to inherited backup',issue)
            assert user.read_bytes().endswith(extra)
            backup.write_bytes(original)
        apply(candidate,review(candidate),'remove')
        assert not os.path.lexists(state)
        assert review(candidate)['mode']=='none'
        assert prefs.read_bytes()==b'user_pref("unrelated",true);\n'
        if kind=='empty':
            assert not os.path.lexists(chrome) and not user.exists()
        else:
            assert chrome.lstat().st_ino==inode
            if kind=='relative':assert os.readlink(chrome)=='local-style'
            assert (chrome/'userChrome.css').read_bytes()==b'/* original local CSS */\n'
            assert (chrome/'userContent.css').read_bytes()==b'/* leave this alone */\n'
            assert (chrome/'assets/other').read_bytes()==b'other-edited'
            assert user.read_bytes()==original+extra
            assert next(profile.glob('.aurora-firefox-backup-*/original-user.js')).read_bytes()==original
        # Exercise the rollback sequence, even in the presence of custom
        # files and post-install settings. Use the old installer's public
        # profile interface only after the new markers are fully removed.
        assert review(previous)['mode']=='none'
        saved=identity(chrome) if kind!='empty' else None
        saved_user=user.read_bytes() if user.exists() else None
        apply(previous,review(previous),mode)
        assert review(previous)['mode']==mode
        apply(previous,review(previous),'remove')
        assert review(previous)['mode']=='none'
        if kind!='empty':
            assert saved==identity(chrome)
            assert user.read_bytes()==saved_user
        else:
            assert not os.path.lexists(chrome) and not user.exists()
        print('PASS',before['version'],mode,kind,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--before',type=Path,required=True)
    parser.add_argument('--candidate',type=Path,default=CURRENT)
    args=parser.parse_args()
    for mode in ['opaque','alpha','glass']:
        for kind in ['empty','custom','relative','chain']:
            exercise(args.before.resolve(),args.candidate.resolve(),mode,kind)
