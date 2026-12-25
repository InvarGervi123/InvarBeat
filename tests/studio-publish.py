"""Rehearse the real publication path in a disposable local repository with no network remote."""
from contextlib import chdir
from pathlib import Path
import os
import shutil
from tempfile import TemporaryDirectory

from scripts.studio_data import Studio, load_json
from scripts.studio_release import git, release

source = Path.cwd()
with TemporaryDirectory() as folder, chdir(folder):
    remote = Path(folder) / "private.git"
    git("init", "--bare", "-b", "main", str(remote))
    checkout = Path(folder) / "project"
    checkout.mkdir()
    with chdir(checkout):
        git("init", "-b", "main")
        git("config", "user.name", "Local Test")
        git("config", "user.email", "local@example.invalid")
        git("remote", "add", "origin", str(remote))
        for tree in ("public", "src", "scripts", "tests", "corrections"):
            shutil.copytree(source/tree, tree, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("NOTICE","LICENSE","tsconfig.json","index.html","package.json","package-lock.json",
                     "playwright.config.ts","CHANGELOG.md",".gitignore",".gitattributes"):
            shutil.copyfile(source/name, name)
        git("add", ".")
        print("Fixture bytes", sum(p.stat().st_size for p in Path("public").rglob("*") if p.is_file()))
        print(git("count-objects","-vH"))
        git("commit","-m","Create private release fixture")
        assert Path(git("remote","get-url","origin")).resolve() == remote.resolve()
        git("push","origin","main")
        deps = Path("node_modules").resolve()
        if os.name=="nt":
            import _winapi
            _winapi.CreateJunction(str(source / "node_modules"), str(deps))
        else:
            deps.symlink_to(source/"node_modules", target_is_directory=True)
        try:
            draft=Studio()
            draft.persist()
            draft.configure(dict(version=1, values=dict(gate=-38, accent="#e98511",brand="Studio test"), songs={}))
            draft.songs[0]["featured"]=True
            draft.persist()
            result=release(draft,"1.7.1","Local rehearsal",lambda msg:print(msg,flush=True),"PUSH origin/main 1.7.1")
            assert git("rev-parse","HEAD")==git("--git-dir",str(remote),"rev-parse","main")
            assert not git("status","--porcelain")
            assert load_json(Path("public/site.json"))["values"]["gate"]==-38
            assert not git("diff","HEAD~1","HEAD","--","public/songs")
            restored=Studio()
            restored.restore(result.split()[-1])
            restored.validate()
            assert restored.config==load_json(source/"public/site.json")
            assert restored.songs==load_json(source/"public/catalog.json")
            print("Verified local bare HEAD, asset preservation and draft rollback",result)
        finally:
            if os.name=="nt":
                deps.rmdir()
            else:
                deps.unlink()
