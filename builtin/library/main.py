"""Read display metadata without starting a device or importing a resource."""
from pathlib import Path
from urllib.parse import urlencode
import catalog
import languages
from corig import App, tr


class Library:
    devices = {}
    page = Path(catalog.__file__).resolve().parents[1] / "web/library.html"
    global_settings = True
    refresh_seconds = 1
    live = True

    def fields(self, snapshot: dict) -> list[str]:
        rows = []
        for item in catalog.search(""):
            folder, info = catalog.find(item["id"])
            labels = languages.dictionary(folder, languages.LANGUAGE)
            tags = info["tags"]
            native = "instrument_sha256" in info
            title = info.get("name", tags[1] if native and len(tags)>1 else item["id"])
            summary = info.get("summary", tags[-1] if native and len(tags)>2 else info["description"])
            title = labels.get("catalog.name",title)
            summary = labels.get("catalog.summary",summary)
            groups = ";".join(urlencode(dict(g,name=labels.get("category."+g["id"],
                              labels.get("catalog.category",g["name"])))) for g in info["categories"])
            rows.extend([item["id"], groups, title, summary, item["version"], item["source"],
                         item.get("ui", ""), " ".join(tags)])
        return rows


app = App(tr("library"))
app.show(Library())
app.run()