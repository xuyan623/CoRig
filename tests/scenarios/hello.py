"""A live counter shared by Web and CLI clients."""
from corig import App, tr

app = App(tr("hello"))
count = 0


@app.action
def increment() -> None:
    global count
    count += 1


@app.action
def reset() -> None:
    global count
    count = 0


app.show(tr("hello_world"), value=lambda: count)
app.run()
