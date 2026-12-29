"""Two concurrent CLI processes must share an instance even during slow initialization."""
from concurrent.futures import ThreadPoolExecutor
import json
import subprocess

import evidence
from dsh_discovery import install_test_kit


def main():
    tmp = evidence.workspace()
    target, _, env, _ = install_test_kit(tmp)
    project = tmp/"delivered"
    project.mkdir()
    entry = project/"main.py"
    body = ("from corig import App, ui\nimport time, os\n"
            "with open('starts.txt','a') as log: print(os.getpid(),file=log)\n"
            "time.sleep(.45)\napp = App('revision 1')\n"
            "app.show(ui.text('Input', name='value'))\napp.run()\n")
    entry.write_text(body, "utf8")

    def cli(*args):
        return json.loads(subprocess.check_output([target/"corig.exe", *args], env=env, cwd=project, timeout=50))

    args = ["run", "--hidden", "--managed", "--reuse", "--sidebar"]
    try:
        with ThreadPoolExecutor(2) as workers:
            jobs = [workers.submit(cli, *args, path) for path in (entry, project)]
            first, second = [job.result() for job in jobs]
        assert first["app"] == second["app"] and first["pid"] == second["pid"]
        assert {first["reused"],second["reused"]} == {True,False}
        assert (project/"starts.txt").read_text().splitlines() == [str(first["pid"])]
        assert not cli("desktop", "--focus", "--app", first["app"])["focused"]
        entry.write_text(body.replace("revision 1", "revision 2"), "utf8")
        old = cli(*args, project)
        assert old["reused"] and old["title"] == "revision 1" and old["app"] == first["app"]
        cli("stop", "--app", first["app"])
        new = cli(*args, entry)
        assert not new["reused"] and new["app"] != old["app"] and new["title"] == "revision 2"
        assert len((project/"starts.txt").read_text().splitlines()) == 2
        cli("stop", "--app", new["app"])
        desktop = cli("run", "--hidden", project)
        assert "entry" not in cli("list")[0]
        assert cli("list", "--entries")[0]["entry"] == str(entry)
        assert cli(*args, entry)["app"] == desktop["app"]
        assert len((project/"starts.txt").read_text().splitlines()) == 3
        print("PASS: concurrent open, managed and native desktop reuse, changed source after stop")
    finally:
        for app in cli("list"):
            cli("stop", "--app", app["app"])


if __name__ == "__main__":
    main()
